output "archive_bucket" {
  value = aws_s3_bucket.archive.bucket
}

output "archiver_access_key_id" {
  value = aws_iam_access_key.archiver.id
}

output "archiver_secret_access_key" {
  value     = aws_iam_access_key.archiver.secret
  sensitive = true
}