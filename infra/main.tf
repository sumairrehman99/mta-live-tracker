terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region
}


# Bucket for the archived Parquet files
resource "aws_s3_bucket" "archive" {
  bucket = var.archive_bucket_name
}

resource "aws_s3_bucket_public_access_block" "archive" {
  bucket                  = aws_s3_bucket.archive.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Delete archived files after 30 days to keep costs low
resource "aws_s3_bucket_lifecycle_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    id     = "expire-old-arrivals"
    status = "Enabled"

    filter {
      prefix = "arrivals/"
    }

    expiration {
      days = 30
    }
  }
}


# Bucket where Athena saves query results
resource "aws_s3_bucket" "athena_results" {
  bucket = var.athena_results_bucket_name
}

resource "aws_s3_bucket_public_access_block" "athena_results" {
  bucket                  = aws_s3_bucket.athena_results.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "athena_results" {
  bucket = aws_s3_bucket.athena_results.id

  rule {
    id     = "expire-query-results"
    status = "Enabled"

    filter {}

    expiration {
      days = 7
    }
  }
}


# User for the archiver: can only write files into arrivals/
resource "aws_iam_user" "archiver" {
  name = "mta-archiver"
}

resource "aws_iam_user_policy" "archiver" {
  name = "mta-archiver-write"
  user = aws_iam_user.archiver.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = "${aws_s3_bucket.archive.arn}/arrivals/*"
      }
    ]
  })
}

resource "aws_iam_access_key" "archiver" {
  user = aws_iam_user.archiver.name
}


# Athena workgroup with a 1 GB scan limit per query as a cost guard
resource "aws_athena_workgroup" "mta" {
  name          = "mta"
  force_destroy = true

  configuration {
    enforce_workgroup_configuration = true
    bytes_scanned_cutoff_per_query  = 1073741824

    result_configuration {
      output_location = "s3://${aws_s3_bucket.athena_results.bucket}/results/"
    }
  }
}

# User for the Spark job: reads the archive, writes to summaries/
resource "aws_iam_user" "spark" {
  name = "mta-spark"
}

resource "aws_iam_user_policy" "spark" {
  name = "mta-spark-read-write"
  user = aws_iam_user.spark.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = aws_s3_bucket.archive.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${aws_s3_bucket.archive.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:DeleteObject"]
        Resource = "${aws_s3_bucket.archive.arn}/summaries/*"
      }
    ]
  })
}

resource "aws_iam_access_key" "spark" {
  user = aws_iam_user.spark.name
}