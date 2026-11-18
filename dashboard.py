import streamlit as st
import json
import os
import boto3

# 1. Page Config
st.set_page_config(page_title="LogSentry Dashboard", page_icon="🛡️", layout="wide")
st.title("🛡️ LogSentry: AI-Powered DevOps Monitor")
st.markdown("Live telemetry and AI incident reports for Nginx/Docker environments.")

# 2. Load Local Metrics
try:
    with open("metrics.json", "r") as f:
        metrics = json.load(f)
except FileNotFoundError:
    metrics = {"lines_seen": 0, "noise_filtered": 0, "duplicates_dropped": 0, "anomalies_analyzed": 0}

# 3. Render Top Metrics Row
cols = st.columns(4)
cols[0].metric("Total Lines Scanned", metrics.get("lines_seen", 0))
cols[1].metric("Noise Filtered", metrics.get("noise_filtered", 0))
cols[2].metric("Duplicates Dropped", metrics.get("duplicates_dropped", 0))
cols[3].metric("Anomalies Analyzed", metrics.get("anomalies_analyzed", 0))

st.divider()
st.subheader("Cloud Incident Reports (AWS S3)")

# 4. Fetch AI Reports from S3
s3_bucket = os.environ.get("S3_BUCKET_NAME")
region = os.environ.get("AWS_REGION", "ap-south-1")

if not s3_bucket:
    st.warning("S3_BUCKET_NAME environment variable not set. Cannot fetch reports.")
else:
    try:
        s3_client = boto3.client("s3", region_name=region)
        response = s3_client.list_objects_v2(Bucket=s3_bucket, Prefix="reports/")

        if "Contents" in response:
            # Sort items by newest first and grab the top 5
            items = sorted(response["Contents"], key=lambda x: x["LastModified"], reverse=True)[:5]

            for item in items:
                key = item["Key"]
                # Pull the actual JSON file from S3
                obj = s3_client.get_object(Bucket=s3_bucket, Key=key)
                data = json.loads(obj["Body"].read().decode("utf-8"))

                # Create an interactive dropdown for each incident
                timestamp = data.get("timestamp", key).replace("T", " ")[:19]
                with st.expander(f"🚨 Incident Report: {timestamp}"):
                    st.caption("Raw Log Trigger")
                    st.code(data.get("raw_log"), language="bash")

                    analysis = data.get("analysis", {})
                    st.markdown(f"**AI Summary:** {analysis.get('summary')}")
                    st.markdown(f"**System Impact:** {analysis.get('impact')}")
                    st.markdown(f"**Suggested Fix / Command:** `{analysis.get('investigation_command')}`")
        else:
            st.info("No incident reports found in S3 yet. Inject an anomaly to see it here!")

    except Exception as e:
        st.error(f"Failed to connect to AWS S3: {str(e)}")

