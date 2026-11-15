terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

# Use the region where you are working
provider "aws" {
  region = "ap-south-1"
}

# 1. Create a randomized S3 bucket for the JSON reports
# Using a random suffix because S3 bucket names must be globally unique
resource "random_id" "bucket_suffix" {
  byte_length = 4
}

resource "aws_s3_bucket" "logsentry_reports" {
  bucket        = "logsentry-reports-${random_id.bucket_suffix.hex}"
  force_destroy = true # Allows easy cleanup later
}

# 2. Create the IAM Role for the EC2 instance
resource "aws_iam_role" "logsentry_ec2_role" {
  name = "logsentry-ec2-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ec2.amazonaws.com"
        }
      }
    ]
  })
}

# 3. Create a strict Least-Privilege IAM Policy
resource "aws_iam_policy" "logsentry_policy" {
  name        = "logsentry-strict-policy"
  description = "Allows writing to the specific Logsentry S3 bucket and invoking Bedrock models"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # Scope strictly to the exact bucket ARN
        Effect = "Allow"
        Action = "s3:PutObject"
        Resource = "${aws_s3_bucket.logsentry_reports.arn}/*"
      },
      {
        # Allow invoking Bedrock models (we leave this broad for models so we can easily swap them)
        Effect = "Allow"
        Action = "bedrock:InvokeModel"
        Resource = "*"
      }
    ]
  })
}

# Attach the policy to the role
resource "aws_iam_role_policy_attachment" "logsentry_attach" {
  role       = aws_iam_role.logsentry_ec2_role.name
  policy_arn = aws_iam_policy.logsentry_policy.arn
}

# 4. Create the Instance Profile (This is what actually attaches to the EC2 instance)
resource "aws_iam_instance_profile" "logsentry_profile" {
  name = "logsentry-ec2-profile"
  role = aws_iam_role.logsentry_ec2_role.name
}

# Output the generated bucket name so we know where to tell the Python script to send logs
output "s3_bucket_name" {
  value = aws_s3_bucket.logsentry_reports.bucket
}

output "iam_instance_profile_name" {
  value = aws_iam_instance_profile.logsentry_profile.name
}
