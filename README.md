# 🛡️ LogSentry

**An AI-powered log monitor that triages server errors using Amazon Bedrock, so you don't have to read every log line.**

![Python](https://img.shields.io/badge/Python-3.x-blue?logo=python&logoColor=white)
![AWS](https://img.shields.io/badge/AWS-Bedrock%20%7C%20S3%20%7C%20IAM-orange?logo=amazonaws&logoColor=white)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?logo=terraform&logoColor=white)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)

---

## 📖 About

LogSentry is a small Python daemon that runs on an EC2 instance and watches Nginx/Docker log files in real time. When something looks wrong, it:

1. ignores known harmless noise,
2. makes sure the same error isn't sent for analysis again and again,
3. asks an LLM on **Amazon Bedrock** what went wrong and how to fix it,
4. validates the answer, and
5. saves it as a structured incident report in **S3**, which a **Streamlit** dashboard can display.

I built this project to learn how DevOps and GenAI fit together: log monitoring, cloud cost control, least-privilege IAM, Infrastructure as Code, and CI.

---

## ✨ Features

- **Real-time log tailing** of Nginx/Docker logs
- **Noise filtering** with regex patterns (`known_errors.json`), so things like `favicon.ico` 404s and load balancer health checks are skipped
- **Deduplication cache** (5-minute window) so one repeated error triggers only one LLM call
- **AI incident analysis** via the Amazon Bedrock `Converse` API
- **Structured output**: summary, system impact and a suggested fix command, validated with Pydantic
- **Terraform-provisioned infrastructure**: S3 bucket and IAM instance profile
- **No hardcoded AWS keys**: credentials come from the EC2 IAM role
- **Streamlit dashboard** showing local metrics and past incident reports from S3
- **Pytest tests** run automatically with GitHub Actions

---

## 🏗️ Architecture

```
 Nginx / Docker logs
        │
        ▼
┌─────────────────┐   known noise    ┌──────────┐
│    sentry.py    │ ───────────────▶ │ dropped  │
│  (log tailing)  │                  └──────────┘
└────────┬────────┘
         │ new error
         ▼
┌─────────────────┐   seen < 5 min   ┌──────────┐
│ Normalize + MD5 │ ───────────────▶ │ skipped  │
│  dedup cache    │                  └──────────┘
└────────┬────────┘
         │ unseen error
         ▼
┌─────────────────┐
│ Amazon Bedrock  │  (Converse API, Nova Lite)
│  incident triage│
└────────┬────────┘
         ▼
┌─────────────────┐
│ Pydantic check  │  invalid output → safe fallback
└────────┬────────┘
         ▼
┌─────────────────┐        ┌────────────────────┐
│    S3 bucket    │ ◀───── │ metrics.json (local)│
│ (incident JSONs)│        └─────────┬──────────┘
└────────┬────────┘                  │
         └─────────────┬─────────────┘
                       ▼
              ┌─────────────────┐
              │  dashboard.py   │
              │   (Streamlit)   │
              └─────────────────┘
```

### How it works

1. **Ingestion and noise filtering (`sentry.py`)**: The daemon tails the log file and checks each new line against regex patterns in `known_errors.json`. Matching lines are dropped immediately.
2. **Normalization and caching**: Dynamic parts of a line (IP addresses, PIDs, timestamps) are stripped, and the cleaned line is hashed with MD5. If the same hash appeared in the last 5 minutes, it's skipped. This keeps API calls (and cost) low.
3. **AI triage with Amazon Bedrock**: New errors are sent to Bedrock using the model-agnostic `Converse` API. The prompt asks for strict JSON containing a summary, the impact, and a suggested terminal command.
4. **Validation with Pydantic**: The response is parsed and validated. If the model returns malformed output (like extra markdown fences), the error is caught and the daemon falls back safely instead of crashing.
5. **Storage in S3 (Boto3)**: The validated report and the original log line are uploaded to the S3 bucket as an incident archive.
6. **Dashboard (`dashboard.py`)**: A Streamlit app reads local counters from `metrics.json` and pulls incident reports from S3 using Boto3.

---

## 🧠 Design Decisions & What I Learned

**Why IAM Instance Profiles and Terraform instead of access keys?**
Putting AWS keys in a `.env` file is risky. With Terraform I created an IAM instance profile so EC2 gets temporary credentials automatically. The policy only allows `s3:PutObject` on one specific bucket and `bedrock:InvokeModel`, nothing else.

**Why the `Converse` API and Amazon Nova Lite?**
I first planned to use a third-party model, but ran into AWS Marketplace agreement and quota restrictions on my account. Because I used the `Converse` API, I could switch to Amazon's own **Nova Lite** by changing the model ID (an environment variable) without rewriting the request logic. This taught me why keeping the model layer swappable matters.

**Why a hash-based cache?**
If a database goes down, Nginx can log hundreds of identical errors in seconds. Hashing the normalized line means the LLM is called once for that error instead of hundreds of times.

**Why Pydantic?**
LLM output is not always in the format you asked for. Pydantic validates the structure so bad responses are handled gracefully.

---

## 🛠️ Tech Stack

| Area | Tools |
|---|---|
| Language & logic | Python 3, Regex, MD5 hashing, Pydantic |
| Cloud | AWS EC2, S3, IAM, Amazon Bedrock (Nova Lite) |
| AWS regions | `ap-south-1` (Mumbai), `us-east-1` (N. Virginia) |
| AWS SDK | Boto3 (Converse API) |
| Infrastructure as Code | Terraform (AWS provider) |
| Dashboard | Streamlit |
| Testing & CI | Pytest, GitHub Actions |

---

## 📁 Repository Structure

```
LogSentry/
├── sentry.py                 # Main daemon: log tailing, dedup cache, Bedrock + S3 calls
├── dashboard.py              # Streamlit dashboard
├── main.tf                   # Terraform: S3 bucket + IAM role/instance profile
├── known_errors.json         # Regex patterns for noise to ignore
├── test_sentry.py            # Pytest tests (regex filtering + deduplication)
├── requirements.txt          # Python dependencies
└── .github/
    └── workflows/
        └── test.yml          # CI: runs tests on every push
```

---

## 🚀 Getting Started

### Prerequisites

- An AWS account with Amazon Bedrock model access enabled for your chosen model
- Terraform installed
- Python 3.9+
- An EC2 instance (Linux) running Nginx or Docker containers

### 1. Clone the repo

```bash
git clone https://github.com/<your-username>/LogSentry.git
cd LogSentry
```

### 2. Provision the infrastructure

```bash
terraform init
terraform plan
terraform apply
```

This creates the S3 bucket (with a random suffix for a unique name) and the IAM instance profile. Attach the instance profile to your EC2 instance.

### 3. Install dependencies

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
export AWS_REGION=ap-south-1
export BEDROCK_MODEL_ID=apac.amazon.nova-lite-v1:0
export S3_BUCKET_NAME=<bucket-name-from-terraform-output>
export LOG_FILE_PATH=/var/log/nginx/error.log
```

> The variable names above are examples. Match them to what `sentry.py` reads.

### 5. Run the daemon

```bash
python3 sentry.py
```

### 6. Launch the dashboard

```bash
streamlit run dashboard.py
```

---

## 🧪 Running the Tests

```bash
pytest -v
```

The tests cover the regex noise filter and the deduplication logic. GitHub Actions runs them on every push.

---

## ⚠️ Limitations

Being honest about where this project stands:

- The dedup cache is in memory, so it resets if the daemon restarts.
- It watches a single log file; multi-file or multi-host monitoring isn't supported yet.
- AI suggestions are a starting point and should be reviewed by a human before running any command.
- Incident reports are read from S3 by the dashboard without pagination, which won't scale to very large volumes.

---

## 🔭 Future Improvements

- [ ] Alerts through Slack or SNS for high-severity incidents
- [ ] Dockerize the daemon and dashboard
- [ ] Persistent dedup cache (Redis or DynamoDB)
- [ ] Severity levels and filtering on the dashboard
- [ ] Multi-file / multi-host log support
- [ ] Run as a `systemd` service

---

## 📚 Key Takeaways

- Using IAM roles instead of static credentials
- Writing least-privilege IAM policies
- Provisioning cloud resources with Terraform
- Controlling LLM costs with caching
- Validating LLM output before trusting it
- Setting up CI with GitHub Actions and Pytest

---

## 👤 Author

**Preet Yadav**
| Aspiring DevOps / MLOps Engineer

[LinkedIn](https://linkedin.com/in/preetyadav319) · [GitHub](https://github.com/preetyadav270904-ctrl)

---

⭐ If you found this useful, feel free to star the repo!
