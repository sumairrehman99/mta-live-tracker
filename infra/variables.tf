variable "region" {
  type    = string
  default = "us-east-1"
}

variable "archive_bucket_name" {
  type = string
}

variable "athena_results_bucket_name" {
  type = string
}