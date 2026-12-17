# Account email through Google Apps Script

1. Open [Apps Script](https://script.google.com/home) with the intended sending account. Create a standalone private project and replace Code.gs with [HavenMail.gs](HavenMail.gs).
2. Run setup once and authorize sending email. Find HAVEN_SECRET under Project Settings → Script properties. Never share this key or commit it.
3. Deploy → New deployment → Web app. Execute as yourself and allow Anyone (including unsigned visitors). Only signed Haven requests can send codes. Keep editor access private. If your organization disallows anonymous deployments, contact its administrator.
4. In Haven as admin open Settings → Set up Google Apps Script email delivery. Enter the deployment ID (not the URL), signing key and current admin password. Verify and save performs a signed quota check without sending mail.
5. Request a code and check the recipient inbox and spam folder. A successful quota check does not confirm inbox delivery. For updates edit the existing deployment and select a new version. To rotate the key delete HAVEN_SECRET, run setup again and reconnect Haven. Archive unused deployments.

Haven counts attempts including failures across verification, address changes and both reset flows. Allow one minute between requests. Rolling 24-hour limits are six per account, six per destination and sixty per installation. Google also applies [service quotas](https://developers.google.com/apps-script/guides/services/quotas). Requests are never automatically retried. Email uses fixed templates without links. The script stores short-lived request IDs and hashed destinations, pruned on the next send. No mailbox read access is required.
