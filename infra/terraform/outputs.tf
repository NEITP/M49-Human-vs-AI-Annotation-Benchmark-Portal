output "kms_key_arn" {
  value = aws_kms_key.workload.arn
}

output "vpc_id" {
  value = aws_vpc.main.id
}

output "github_oidc_role_arn" {
  value = aws_iam_role.github_deploy.arn
}

output "runtime_secret_arn" {
  value = aws_secretsmanager_secret.runtime.arn
}
