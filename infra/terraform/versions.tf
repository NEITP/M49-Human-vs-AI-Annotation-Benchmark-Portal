terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }

  # Uncomment and configure per environment for encrypted remote state + locking:
  # backend "s3" {
  #   bucket         = "annotabench-m49-tfstate-prod"
  #   key            = "prod/terraform.tfstate"
  #   region         = "ap-southeast-1"
  #   encrypt        = true
  #   dynamodb_table = "annotabench-m49-tfstate-locks"
  # }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      env         = var.environment
      service     = var.service_name
      owner       = var.owner_tag
      cost_center = var.cost_center
      managed_by  = "terraform"
    }
  }
}
