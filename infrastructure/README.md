# AWS Architecture Diagram

```mermaid
flowchart TB
    Internet(("Internet"))

    subgraph AWS["AWS Cloud - us-east-2 (Ohio)"]
        subgraph VPC["VPC: 10.0.0.0/16"]
            IGW["Internet Gateway"]
            subgraph Public["Public Subnets"]
                direction LR
                PUB_A["Public Subnet A<br/>10.0.1.0/24"]
                PUB_B["Public Subnet B<br/>10.0.2.0/24"]
            end
            subgraph Private["Private Subnets"]
                direction LR
                PRIV_A["Private Subnet A<br/>10.0.11.0/24"]
                PRIV_B["Private Subnet B<br/>10.0.12.0/24"]
            end
            EIP["Elastic IP<br/>EC2_PUBLIC_IP"]
            subgraph EC2["EC2 - t4g.small"]
                direction TB
                SG_EC2["EC2 Security Group<br/>Inbound: 80 / 443<br/>Outbound: All"]
                subgraph Docker["Docker Compose"]
                    CADDY["Caddy 2.11<br/>Reverse Proxy<br/>HTTPS / TLS"]
                    API["FastAPI<br/>Python 3.12"]
                end
                SSM["AWS Systems Manager<br/>Session Manager"]
            end
            subgraph RDS["Amazon RDS"]
                SG_RDS["RDS Security Group<br/>Inbound: TCP 5432<br/>Source: EC2 Security Group"]
                DB[("PostgreSQL 17.12<br/>db.t4g.micro<br/>20 GiB gp3")]
            end
            subgraph IAM["IAM"]
                ROLE["EC2 IAM Role"]
                SSM_POLICY["AmazonSSMManagedInstanceCore"]
                SECRET_POLICY["Secrets Manager<br/>GetSecretValue"]
            end
            SECRET["AWS Secrets Manager<br/>Application DB Credentials"]
        end
    end
    Internet --> IGW
    IGW --> PUB_A
    PUB_A --> EIP
    EIP --> SG_EC2
    SG_EC2 --> CADDY
    CADDY --> API
    API --> SG_RDS
    SG_RDS --> DB
    API -.-> SECRET
    ROLE --> SSM_POLICY
    ROLE --> SECRET_POLICY
    SECRET_POLICY --> SECRET
    SSM_POLICY -.-> SSM
    SSM -.-> EC2
    PUB_B -.-> IGW
    PRIV_A -.-> DB
    PRIV_B -.-> DB
    classDef public fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef private fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef security fill:#fef3c7,stroke:#d97706,color:#78350f
    class PUB_A,PUB_B public
    class PRIV_A,PRIV_B,DB private
    class SG_EC2,SG_RDS,ROLE,SSM_POLICY,SECRET_POLICY security
```

# Infrastructure Planning

## 1. Architecture Objectives

The infrastructure is designed to meet the following objectives:

- Deploy the LibraryAgent application in AWS.
- Use a production-oriented architecture while keeping infrastructure costs as low as possible.
- Expose the application securely over HTTPS.
- Keep the database in private subnets, without direct public access.
- Restrict database access to the application server.
- Use AWS Systems Manager Session Manager to access the EC2 instance without exposing SSH.
- Store database credentials securely in AWS Secrets Manager.
- Provision and manage infrastructure using Terraform.

## 2. AWS Region

| Property | Value |
|---|---|
| AWS Region | `us-east-2` |
| Region name | US East (Ohio) |

## 3. Network Architecture

The infrastructure uses a Virtual Private Cloud (VPC) with the CIDR block `10.0.0.0/16`.

| Resource | CIDR / Configuration |
|---|---|
| VPC | `10.0.0.0/16` |
| Public Subnet A | `10.0.1.0/24` |
| Public Subnet B | `10.0.2.0/24` |
| Private Subnet A | `10.0.11.0/24` |
| Private Subnet B | `10.0.12.0/24` |

The public subnets provide internet connectivity to the EC2 instance through an Internet Gateway.

The private subnets are reserved for the database. They do not provide direct public access.

The application server uses an Elastic IP to provide a stable public IP address.

## 4. Compute Layer

| Property | Configuration |
|---|---|
| Service | Amazon EC2 |
| Instance type | `t4g.small` |
| Architecture | ARM64 |
| Operating system | Amazon Linux 2023 |
| Storage | 20 GiB gp3 |
| Access | AWS Systems Manager Session Manager |

The EC2 instance hosts the application containers using Docker Compose.

## 5. Application Layer

| Component | Configuration |
|---|---|
| Reverse proxy | Caddy 2.11 |
| Application framework | FastAPI |
| Python version | 3.12 |
| Container orchestration | Docker Compose |
| HTTPS | Caddy with automatic TLS certificate management |

Caddy acts as a reverse proxy, handling incoming HTTPS requests and forwarding them to the FastAPI application.

## 6. Database Layer

| Property | Configuration |
|---|---|
| Service | Amazon RDS |
| Engine | PostgreSQL 17.12 |
| Instance class | `db.t4g.micro` |
| Storage | 20 GiB gp3 |
| Availability | Single-AZ |
| Public access | Disabled |
| Port | `5432` |

The database is deployed in private subnets and accepts connections only from the EC2 security group.

## 7. Security

The infrastructure implements the following security measures:

- The RDS instance is not publicly accessible.
- The RDS security group allows inbound PostgreSQL traffic only from the EC2 security group.
- The EC2 security group allows inbound traffic only on ports `80` and `443`.
- SSH access is not exposed.
- EC2 administration is performed through AWS Systems Manager Session Manager.
- Database credentials are stored in AWS Secrets Manager.
- The EC2 instance uses an IAM role to access the required AWS services.
- HTTPS is enabled through Caddy.

## 8. Cost Optimization Decisions

The architecture uses the following cost optimization strategies:

- A single EC2 instance instead of a managed container orchestration service.
- A small ARM-based EC2 instance.
- A small Single-AZ RDS instance.
- No NAT Gateway, avoiding its hourly and data processing charges.
- No Application Load Balancer.
- No Redis or additional caching infrastructure.
- No unnecessary AWS services.

This architecture prioritizes low operating costs while retaining essential production-oriented security practices.

**Important:** This configuration does not provide high availability or automatic horizontal scaling. A single EC2 instance and a Single-AZ database represent potential single points of failure.

## 9. Deployment Strategy

The deployment process follows these steps:

1. Provision the AWS infrastructure using Terraform.
2. Retrieve the EC2 instance information and RDS endpoint.
3. Connect to the EC2 instance using AWS Systems Manager Session Manager.
4. Install Git and clone the application repository.
5. Create the application database user in PostgreSQL.
6. Configure the application's environment variables.
7. Install Docker Compose and the required Buildx plugin, if necessary.
8. Build the application image and run the database migrations.
9. Start the application containers.
10. Verify that the application is accessible over HTTPS.

# Deploy to AWS with Terraform

## Prerequisites

Before deploying the infrastructure, make sure the following tools are installed and configured:

- AWS CLI
- Terraform
- Docker
- Docker Compose

You must also have valid AWS credentials with the permissions required to create and manage the infrastructure resources.

## 1. Terraform Configuration

### 1.1 Access the Terraform directory

From the repository root, run:

```powershell
cd infrastructure/terraform
```

### 1.2 Create the variables file

Copy the example variables file:

```powershell
cp terraform.tfvars.example terraform.tfvars
```

Open `terraform.tfvars` and configure the required values.

### 1.3 Configure the variables

The following variables are used by the Terraform configuration:

| Variable | Description |
|---|---|
| `project_name` | Project name used to identify AWS resources. |
| `environment` | Deployment environment, such as `production`. |
| `aws_region` | AWS region where the infrastructure will be deployed. |
| `aws_access_key` | AWS access key, if static credentials are being used. |
| `aws_secret_key` | AWS secret access key, if static credentials are being used. |
| `db_name` | PostgreSQL database name. |
| `db_master_username` | PostgreSQL master username. |
| `db_instance_class` | RDS instance class. |
| `database_secret` | AWS Secrets Manager configuration for database credentials. |

**Security recommendation:** Prefer AWS CLI profiles, environment-based credentials, or IAM roles instead of storing static AWS credentials in Terraform configuration files.

## 2. RDS Configuration Considerations

Before deploying the infrastructure, review the following RDS settings.

### 2.1 Automatic backups

```hcl
backup_retention_period = 0
```

- `0`: Disables automated backups.
- `1` to `n`: Enables automated backups and specifies the retention period in days.

Disabling automated backups reduces storage costs, but it also removes the ability to restore the database using RDS automated backups.

### 2.2 Deletion protection

```hcl
deletion_protection = true
```

- `true`: Enables deletion protection.
- `false`: Disables deletion protection.

When deletion protection is enabled, the RDS instance cannot be deleted until this setting is disabled.

### 2.3 Final snapshot

```hcl
skip_final_snapshot = true
```

- `true`: Skips the final snapshot when deleting the RDS instance.
- `false`: Creates a final snapshot before deleting the instance.

If `skip_final_snapshot` is set to `false`, configure a final snapshot identifier:

```hcl
final_snapshot_identifier = "${var.project_name}-${var.environment}-final"
```

**Warning:** Skipping the final snapshot means that the database cannot be recovered from that final snapshot after deletion. Make sure you understand the data recovery implications before changing this setting.

## 3. Provision the Infrastructure

### 3.1 Initialize Terraform

```powershell
terraform init
```

This command initializes the Terraform working directory and downloads the required providers.

### 3.2 Validate the configuration

```powershell
terraform validate
```

This command checks whether the Terraform configuration is syntactically valid and internally consistent.

### 3.3 Review the execution plan

```powershell
terraform plan
```

Review the execution plan carefully before applying it.

Make sure Terraform will create the expected resources and will not modify or destroy resources unintentionally.

### 3.4 Apply the configuration

```powershell
terraform apply
```

Terraform displays the execution plan and asks for confirmation.

Enter:

```text
yes
```

Wait for Terraform to finish provisioning the resources.

The output should look similar to the following:

```text
Apply complete! Resources: XX added, 0 changed, 0 destroyed.

Outputs:

aws_account_id = "AWS_ACCOUNT_ID"
aws_caller_arn = "AWS_CALLER_ARN"
aws_region = "us-east-2"
ec2_instance_id = "EC2_INSTANCE_ID"
ec2_instance_type = "t4g.small"
ec2_public_dns = "EC2_PUBLIC_DNS"
ec2_public_ip = "EC2_PUBLIC_IP"
rds_database_name = "library_agent"
rds_endpoint = "RDS_ENDPOINT"
rds_master_secret_arn = "RDS_MASTER_SECRET_ARN"
rds_port = 5432
```

Keep these outputs available. They will be required during the application deployment process.

## 4. Configure Caddy

Caddy acts as the reverse proxy for the FastAPI application.

Open the `Caddyfile` and configure the EC2 public IP address.

Example:

```text
{
    default_sni EC2_PUBLIC_IP
}

EC2_PUBLIC_IP {
    tls {
        issuer acme {
            profile shortlived
        }
    }

    reverse_proxy api:8000
}
```

Replace `EC2_PUBLIC_IP` with the actual public IP address assigned to the EC2 instance.

For example:

```text
{
    default_sni YOUR_PUBLIC_IP
}

YOUR_PUBLIC_IP {
    tls {
        issuer acme {
            profile shortlived
        }
    }

    reverse_proxy api:8000
}
```

**Important:** Caddy's automatic certificate provisioning requires the public IP address to be reachable and the required network traffic to be allowed.

## 5. Access the EC2 Instance

You can connect to the EC2 instance using AWS CloudShell or the AWS CLI from your local machine.

### 5.1 Start an SSM session

Run the following command:

```bash
aws ssm start-session \
  --target EC2_INSTANCE_ID \
  --region us-east-2
```

Replace `EC2_INSTANCE_ID` with the instance ID returned by Terraform.

Once the session starts, you will have access to the EC2 terminal.

### 5.2 Install Git

Install Git:

```bash
sudo dnf install -y git
```

Verify the installation:

```bash
git --version
```

### 5.3 Clone the repository

Create the application directory:

```bash
sudo mkdir -p /opt/library-agent
```

Set the directory ownership:

```bash
sudo chown ssm-user:ssm-user /opt/library-agent
```

Navigate to the directory:

```bash
cd /opt/library-agent
```

Clone the repository:

```bash
git clone --branch develop --single-branch https://github.com/Altair343/library-agent.git
```

The repository will be available at:

```text
/opt/library-agent/library-agent
```

## 6. Create the PostgreSQL Application User

The application should connect to PostgreSQL using a dedicated database user instead of the master account.

### 6.1 Retrieve the master credentials

1. Open the AWS Management Console.
2. Navigate to AWS Secrets Manager.
3. Find the secret associated with the RDS instance.
4. Use the `rds_master_secret_arn` value returned by Terraform to identify the secret.
5. Open the secret and select **Retrieve secret value**.
6. Retrieve the master username and password.

Do not expose these credentials in source code, configuration files committed to Git, or public logs.

### 6.2 Install the PostgreSQL client

Check which package provides the `psql` command:

```bash
sudo dnf provides '*/psql'
```

Install the PostgreSQL 17 client:

```bash
sudo dnf install -y postgresql17
```

### 6.3 Connect to the database

Run:

```bash
psql \
  -h RDS_ENDPOINT \
  -p 5432 \
  -U library_admin \
  -d library_agent \
  -W
```

Replace `RDS_ENDPOINT` with the endpoint returned by Terraform.

The command options are:

- `-h`: PostgreSQL server hostname or endpoint.
- `-p`: PostgreSQL server port.
- `-U`: Database username.
- `-d`: Database name.
- `-W`: Prompts for the user's password.

Enter the master password when prompted.

### 6.4 Create the application user

Once connected, create the application role:

```sql
CREATE ROLE library_app LOGIN;
```

Set its password:

```sql
\password library_app
```

Grant the required database permissions:

```sql
GRANT CONNECT ON DATABASE library_agent TO library_app;
```

```sql
GRANT USAGE, CREATE ON SCHEMA public TO library_app;
```

The application user now has the permissions required to connect to the database and manage objects in the `public` schema.

Exit the PostgreSQL client:

```sql
\q
```

## 7. Configure Environment Variables

Navigate to the repository directory:

```bash
cd /opt/library-agent/library-agent
```

Create the environment file from the example:

```bash
cp .env.example .env
```

Open the file:

```bash
nano .env
```

Configure the environment variables:

```env
LIBRARY_APP_NAME=LibraryAgent
LIBRARY_ENVIRONMENT=production
LIBRARY_DEBUG=false

LIBRARY_DB_HOST=RDS_ENDPOINT
LIBRARY_DB_PORT=5432
LIBRARY_DB_NAME=library_agent
LIBRARY_DB_USER=library_app
LIBRARY_DB_PASSWORD=APPLICATION_DB_PASSWORD

LIBRARY_JWT_SECRET=
LIBRARY_JWT_ISSUER=library-agent
LIBRARY_JWT_AUDIENCE=library-agent-api

LIBRARY_AI_ENABLED=true
LIBRARY_OPENAI_API_KEY=
LIBRARY_AI_MODEL=gpt-4.1-mini
LIBRARY_AI_TIMEOUT_SECONDS=30
LIBRARY_AI_MAX_OUTPUT_TOKENS=500
```

Replace the following placeholders:

- `RDS_ENDPOINT`: The RDS endpoint returned by Terraform.
- `APPLICATION_DB_PASSWORD`: The password configured for the `library_app` user.

Configure the following values as well:

- `LIBRARY_JWT_SECRET`: A strong, randomly generated secret used to sign JWT tokens.
- `LIBRARY_OPENAI_API_KEY`: A valid OpenAI API key if the AI functionality is enabled.

Do not commit the `.env` file to the repository or expose its contents in logs.

To save and close the file in Nano:

1. Press `Ctrl + O` to save.
2. Press `Enter` to confirm the filename.
3. Press `Ctrl + X` to exit.

## 8. Install Docker Compose (Optional)

Amazon Linux 2023 may not include the Docker Compose plugin version required by the project.

If Docker Compose is not installed or the available version is incompatible, install the plugin manually.

**Important:** The versions shown below are examples. Check the official Docker Compose and Buildx release pages before installing them to ensure you are using supported versions.

### 8.1 Create the Docker CLI plugins directory

```bash
sudo mkdir -p /usr/local/lib/docker/cli-plugins
```

### 8.2 Download Docker Compose

```bash
sudo curl -fSL \
  https://github.com/docker/compose/releases/download/v5.6.1/docker-compose-linux-aarch64 \
  -o /usr/local/lib/docker/cli-plugins/docker-compose
```

Make the binary executable:

```bash
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
```

Verify the installation:

```bash
sudo docker compose version
```

### 8.3 Install Docker Buildx if required

If you encounter the following error:

```text
compose build requires buildx 0.17.0 or later
```

Install a compatible Buildx version:

```bash
sudo curl -fSL \
  https://github.com/docker/buildx/releases/download/v0.38.2/buildx-v0.38.2.linux-arm64 \
  -o /usr/local/lib/docker/cli-plugins/docker-buildx
```

Make the binary executable:

```bash
sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx
```

## 9. Build and Deploy the Application

Make sure you are in the repository root directory, where `compose.production.yaml` is located:

```bash
cd /opt/library-agent/library-agent
```

### 9.1 Build the API image

```bash
sudo docker compose -f compose.production.yaml build api
```

### 9.2 Run database migrations

Before starting the application, apply the database migrations:

```bash
sudo docker compose -f compose.production.yaml run --rm --no-deps api alembic upgrade head
```

### 9.3 Start the application

```bash
sudo docker compose -f compose.production.yaml up -d
```

This command starts the application containers in detached mode.

## 10. Useful Commands

### Reload the Caddy configuration

After modifying the Caddyfile, reload the configuration:

```bash
sudo docker compose -f compose.production.yaml exec caddy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
```

### Rebuild and restart the API

After updating the application code, rebuild the API image and recreate the container:

```bash
sudo docker compose -f compose.production.yaml up -d --build api
```

### Create an administrator user

Run:

```bash
sudo docker compose -f compose.production.yaml exec api \
  python -m scripts.create_user \
  --email admin@example.com \
  --role admin
```

### Create a customer user

Run:

```bash
sudo docker compose -f compose.production.yaml exec api \
  python -m scripts.create_user \
  --email cliente@example.com \
  --role customer
```