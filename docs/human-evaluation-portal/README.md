# Human validation survey

Run from `rag-service` in PowerShell:

```powershell
.\Start-HumanEvaluation.ps1
```

Open the [validation form](http://127.0.0.1:8080/) and the [localhost results dashboard](http://127.0.0.1:8081/). The form is available while the server is running. Reviewers enter **Name**, a self-selected six-digit **PIN**, and **EXP**, then click **Continue**. On return, use the same name and PIN to resume. **EXP** is self-reported and has no effect on which items a reviewer sees.

The portal uses the 13 prepared answer-and-evidence items from the sealed research pilot. The dashboard shows reviewer experience, ratings by system, and individual validations, with CSV, JSON, and SQLite backup downloads.

Use `-Initialize` only for a new database. For a disposable example, use `-Demo` and open the form on port 18080 and dashboard on port 18081.

For local Wi-Fi, start the survey with the existing trusted HTTPS options, then share the printed validation URL. The dashboard remains on localhost.

```powershell
.\Start-HumanEvaluation.ps1 -Lan -Certificate 'C:\Private\survey-cert.pem' -PrivateKey 'C:\Private\survey-key.pem' -StudentHost 'survey.example.edu'
```

Replace the certificate paths and name with your own. A certificate that covers the host's IPv4 address can be used without `-StudentHost`.

## Cloudflare Tunnel

Point the tunnel at the reviewer listener on port 8080. Stop the earlier portal instance, then restart it with the exact public HTTPS origin printed by Cloudflare.

```powershell
cloudflared tunnel --url http://127.0.0.1:8080 --http-host-header "127.0.0.1:8080"
```

```powershell
.\Start-HumanEvaluation.ps1 -PublicOrigin 'https://gathering-certainly-again-morrison.trycloudflare.com'
```

Use the first command only to start a tunnel. When Cloudflare gives you a different hostname, pass that origin to the second command. The reviewer port continues to accept localhost traffic. The administrator port stays on localhost and rejects tunnel traffic.
