# AWS ECS Express Mode Deployment

## Architecture

The root `Dockerfile` builds the React dashboard and FastAPI API into one container. Amazon ECS Express Mode runs that container behind an HTTPS Application Load Balancer. Amazon RDS for PostgreSQL stores application data. The frontend and API share one origin, so no production CORS or frontend API URL setting is needed.

AWS App Runner is closed to new customers. AWS recommends ECS Express Mode for new container deployments. ECS Express Mode has no separate service fee, but its Fargate tasks, load balancer, logging, storage, and networking are billed. RDS is an additional billable service. Estimate these resources in the AWS Pricing Calculator before creating them. See [AWS App Runner availability](https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html) and [ECS Express Mode pricing](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-overview.html).

## Requirements

- An AWS account, an AWS Region, and an IAM identity permitted to create ECR, ECS, Fargate, load balancer, IAM roles, RDS, and Secrets Manager resources.
- AWS CLI v2 configured for the account, Docker Desktop, and permission to push to ECR.
- A PostgreSQL database in RDS. Keep it in the same VPC and Region as the ECS service.

## Build and push the app image

Run from the repository root after configuring the AWS CLI profile and choosing a Region:

```powershell
$region = 'ap-south-1'
$accountId = aws sts get-caller-identity --query Account --output text
$repository = "$accountId.dkr.ecr.$region.amazonaws.com/equisense-research"
aws ecr create-repository --repository-name equisense-research --region $region
aws ecr get-login-password --region $region | docker login --username AWS --password-stdin "$accountId.dkr.ecr.$region.amazonaws.com"
docker build -t "$repository`:latest" .
docker push "$repository`:latest"
```

The root `.dockerignore` excludes local `.env` files, databases, tests, and dependency folders from the build context.

## Create and configure AWS resources

1. Create an RDS PostgreSQL instance in the chosen Region and VPC, with a database named `stock_research` and a dedicated application user. Choose storage, backup retention, and instance size after reviewing the current estimate.
2. Create an RDS security group that accepts PostgreSQL traffic on port 5432 only from the ECS task security group. Do not open the database to `0.0.0.0/0`.
3. In the ECS console, create an Express Mode service from the ECR image. Use container port `8080`, health check path `/health`, and the VPC/subnets containing the RDS instance. Use the guided role creation for the task execution and infrastructure roles if available.
4. Store the following values in AWS Secrets Manager, then attach them to the ECS task definition as secrets. Grant the task execution role `secretsmanager:GetSecretValue` and required KMS decrypt access:
   - `DATABASE_URL`: `postgresql+psycopg://DB_USER:URL_ENCODED_PASSWORD@RDS_ENDPOINT:5432/stock_research?sslmode=require`
   - `APP_SECRET_KEY`: a new random value with at least 32 characters
   - `NEWSDATA_API_KEY`: optional NewsData.io key
   - `GROQ_API_KEY`: optional Groq key for chatbot responses
5. Deploy a new ECS task revision and wait for its `/health` check to report the database as healthy.

Keep credentials out of shell history, source files, task-definition JSON, and Git. Percent-encode special characters in the database username/password before building `DATABASE_URL`.

## Verify and clean up

Open the HTTPS application URL from the ECS Express Mode service. Check `/health`, then register, sign in, research a stock, save and reopen a report, and check news when its provider key is configured. Review CloudWatch logs for startup or database errors.

To stop charges, delete the ECS Express Mode service and its resources, then remove the RDS instance and ECR image repository when no longer needed. Deleting RDS deletes its data unless a backup is retained.
