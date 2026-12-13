output "aws_account_id" {
  description = "AWS account ID."
  value       = data.aws_caller_identity.current.account_id
}

output "aws_region" {
  description = "AWS deployment region."
  value       = data.aws_region.current.region
}

output "aws_caller_arn" {
  description = "ARN of the current AWS identity."
  value       = data.aws_caller_identity.current.arn
}


output "rds_endpoint" {
  description = "RDS PostgreSQL endpoint."
  value       = aws_db_instance.postgres.address
}

output "rds_port" {
  description = "RDS PostgreSQL port."
  value       = aws_db_instance.postgres.port
}

output "rds_database_name" {
  description = "Application database name."
  value       = aws_db_instance.postgres.db_name
}

output "rds_master_secret_arn" {
  description = "ARN of the AWS Secrets Manager secret containing the master credentials."
  value       = aws_db_instance.postgres.master_user_secret[0].secret_arn
}

output "ec2_instance_id" {
  description = "ID of the application EC2 instance."
  value       = aws_instance.app.id
}

output "ec2_public_ip" {
  description = "Static public IPv4 address of the application EC2 instance."
  value       = aws_eip.app.public_ip
}

output "ec2_public_dns" {
  description = "Public DNS name of the application EC2 instance."
  value       = aws_eip.app.public_dns
}

output "ec2_instance_type" {
  description = "EC2 instance type."
  value       = aws_instance.app.instance_type
}