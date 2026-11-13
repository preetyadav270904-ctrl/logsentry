import time
import json
import re
import sys
import os
import hashlib
import uuid
from datetime import datetime
import boto3
from pydantic import BaseModel, ValidationError

class LogExplanation(BaseModel):
    summary: str
    impact: str
    investigation_command: str

bedrock_client = boto3.client('bedrock-runtime', region_name=os.environ.get('AWS_REGION', 'ap-south-1'))
s3_client = boto3.client('s3', region_name=os.environ.get('AWS_REGION', 'ap-south-1'))
S3_BUCKET = os.environ.get('S3_BUCKET_NAME')

def load_patterns(config_path):
    with open(config_path, 'r') as f:
        data = json.load(f)
        return [re.compile(pattern) for pattern in data.get("ignore_patterns", [])]

def normalize_log(line):
    line = re.sub(r'\b\d{1,3}(?:\.\d{1,3}){3}\b', '<IP>', line)
    line = re.sub(r'\d{4}[-/]\d{2}[-/]\d{2}[ T]\d{2}:\d{2}:\d{2}', '<TIME>', line)
    line = re.sub(r'\d{2}/[a-zA-Z]{3}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4}', '<TIME>', line)
    line = re.sub(r'\b\d+#\d+\b', '<PID>', line)
    line = re.sub(r'\[\d+\]', '<PID>', line)
    return line

def ask_bedrock(log_line):
    model_id = os.environ.get('BEDROCK_MODEL_ID')
    if not model_id:
        print("Warning: BEDROCK_MODEL_ID not set. Skipping AI explanation.")
        return None

    prompt = (
        f"You are a DevOps assistant. Explain this server error and return ONLY valid JSON "
        f"matching exactly this schema: {{\"summary\": \"string\", \"impact\": \"string\", \"investigation_command\": \"string\"}}. "
        f"Do not include markdown blocks, backticks, or conversational text. "
        f"Error to explain: {log_line}"
    )

    try:
        # Upgraded to the universal Converse API (Model Agnostic)
        response = bedrock_client.converse(
            modelId=model_id,
            messages=[{"role": "user", "content": [{"text": prompt}]}]
        )
        llm_text = response['output']['message']['content'][0]['text'].strip()

        # Strip markdown if hallucinated
        if llm_text.startswith("```json"): llm_text = llm_text[7:]
        elif llm_text.startswith("```"): llm_text = llm_text[3:]
        if llm_text.endswith("```"): llm_text = llm_text[:-3]

        return LogExplanation.model_validate_json(llm_text.strip())

    except ValidationError:
        print(f"[!] Validation Error: LLM returned bad format.")
        return LogExplanation(summary="Format failure.", impact="Unknown", investigation_command="Check raw output.")
    except Exception as e:
        print(f"[!] Bedrock API Error: {e}")
        return LogExplanation(summary="API call failed.", impact="Unknown", investigation_command="Check logs.")

def save_to_s3(explanation, raw_log):
    if not S3_BUCKET:
        print("Warning: S3_BUCKET_NAME not set. Skipping S3 upload.")
        return

    report_id = str(uuid.uuid4())[:8]
    date_str = datetime.now().strftime("%Y-%m-%d")
    key = f"reports/{date_str}/anomaly-{report_id}.json"

    payload = {
        "timestamp": datetime.now().isoformat(),
        "raw_log": raw_log,
        "analysis": explanation.model_dump()
    }

    try:
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=key,
            Body=json.dumps(payload, indent=2),
            ContentType="application/json"
        )
        print(f"[+] Successfully saved report to s3://{S3_BUCKET}/{key}")
    except Exception as e:
        print(f"[!] Failed to save to S3: {e}")

def update_metrics(metrics):
    with open("metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)

def tail_and_filter(log_file_path, patterns):
    metrics = {"lines_seen": 0, "noise_filtered": 0, "duplicates_dropped": 0, "anomalies_analyzed": 0}
    dedup_cache = {}

    try:
        with open(log_file_path, 'r') as f:
            f.seek(0, 2)
            print(f"Listening to {log_file_path}... (Press Ctrl+C to stop)")

            while True:
                line = f.readline()
                if not line:
                    time.sleep(0.5)
                    continue

                metrics["lines_seen"] += 1
                line = line.strip()

                if any(p.search(line) for p in patterns):
                    metrics["noise_filtered"] += 1
                    update_metrics(metrics)
                    continue

                normalized = normalize_log(line)
                line_hash = hashlib.md5(normalized.encode()).hexdigest()
                now = time.time()

                if line_hash in dedup_cache and (now - dedup_cache[line_hash] < 300):
                    print(f"[DEDUPED] Suppressing duplicate error.")
                    metrics["duplicates_dropped"] += 1
                    update_metrics(metrics)
                    continue

                dedup_cache[line_hash] = now
                metrics["anomalies_analyzed"] += 1
                update_metrics(metrics)

                print(f"\n[ANOMALY FOUND] {line}")
                explanation = ask_bedrock(line)

                if explanation:
                    print(f"--> Summary: {explanation.summary}")
                    save_to_s3(explanation, line)

    except KeyboardInterrupt:
        print("\nShutting down LogSentry...")
        sys.exit(0)

if __name__ == "__main__":
    tail_and_filter("test.log", load_patterns("known_errors.json"))
