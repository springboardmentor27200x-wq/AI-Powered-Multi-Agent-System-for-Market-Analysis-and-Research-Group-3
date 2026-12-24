# AWS Lightsail deployment

## Live demo

- **URL:** https://equisense-https-gateway.t0xdknj9kt40w.ap-south-1.cs.amazonlightsail.com/
- **Region:** Asia Pacific (Mumbai), `ap-south-1`
- **Health check:** `/health` should return `200` with both the app and database marked `ok`.

## Architecture

The app runs from the root Docker image on a Lightsail Ubuntu instance using the 2 GB `small_3_1` plan. SQLite is mounted to `/opt/equisense/data` on the instance disk, so normal container restarts preserve accounts and reports. A Lightsail Nano container service runs Nginx as an HTTPS gateway. It forwards traffic to the instance over HTTP using an origin header; the instance Nginx rejects requests without that header. The Lightsail service provides the public HTTPS URL without a custom domain.

The base plan cost is about **$19 USD/month**: $12/month for the 2 GB instance and $7/month for the Nano container service. Transfer overages, taxes, backups, and any other account usage may add charges. See [Lightsail instance bundles](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-bundles.html), [Lightsail pricing](https://aws.amazon.com/lightsail/pricing/), and [container service HTTPS behavior](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-container-services-deployments.html).

## Current configuration

- App container listens on `127.0.0.1:8080` on the instance.
- Persistent SQLite file is `/opt/equisense/data/app.db`.
- The app has a generated, unique `APP_SECRET_KEY`.
- `NEWSDATA_API_KEY` is configured on the live app and was verified with a successful NewsData.io response. `GROQ_API_KEY` must be configured to enable general chatbot responses.
- The instance is a single node. It has no automatic database backup or failover.

## Stop AWS charges

Deleting the two services stops their base monthly charges. Deleting the instance also deletes its SQLite data unless you first create and retain a Lightsail snapshot. Run these commands in PowerShell after signing into the AWS CLI:

```powershell
$aws = "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe"
& $aws lightsail delete-container-service --service-name equisense-https-gateway --region ap-south-1
& $aws lightsail delete-instance --instance-name equisense-research-app --region ap-south-1
& $aws lightsail release-static-ip --static-ip-name equisense-research-ip --region ap-south-1
```

## Alternative AWS architecture

The separate [ECS Express Mode guide](aws-ecs-express-deployment.md) describes a managed PostgreSQL deployment. It uses additional billable services and is not the current demo deployment.
