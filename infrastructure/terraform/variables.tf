variable "project_name" {
  description = "Name of the project."
  type        = string
  default     = "library-agent"
}

variable "environment" {
  description = "Deployment environment."
  type        = string
  default     = "production"
}

variable "aws_region" {
  description = "AWS region where resources will be deployed."
  type        = string
  default     = "us-east-2"
}

variable "aws_access_key" {
  description = "AWS access key."
  type        = string
}

variable "aws_secret_key" {
  description = "AWS secret key."
  type        = string
}

variable "db_name" {
  description = "Name of the application database."
  type        = string
}

variable "db_master_username" {
  description = "Master username for the PostgreSQL database."
  type        = string
}

variable "db_instance_class" {
  description = "RDS PostgreSQL instance class."
  type        = string
}

variable "database_secret" {
  description = "database secrets."
  type        = string
}

variable "ec2_instance_type" {
  description = "EC2 instance type for the application server."
  type        = string
  default     = "t4g.small"
}
