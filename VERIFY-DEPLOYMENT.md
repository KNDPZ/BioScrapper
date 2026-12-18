# BioScrapper v0.1.3a — Deployment verification

1. GitHub repository `KNDPZ/BioScrapper` > Actions: verify the most recent **Test and publish BioScrapper image** run completed successfully.
2. Portainer > Stacks > BioScrapper (repository stack): open the stack, select **Pull and redeploy**, then enable **Re-pull image and redeploy** and confirm.
3. Keep existing `BIOSCRAPPER_DOWNLOAD_HOST` (for example `/media/250/BioScrapper`) and disable prune services. Do not delete `/download` or its `state` subfolder.
4. In a browser open `http://<YOUR_SERVER_IP>:8787/health`: expected `"version":"0.1.3a"`.
5. Open the main WebUI, use Ctrl+Shift+R; bottom-left should say `v0.1.3a`. Sidebar should include **Scraped Artists**. Overview should show **Current activity** and **Collection queue**.
6. If `/health` still returns `0.1.1`, check the stack's image is `ghcr.io/kndpz/bioscrapper:latest`, check Portainer's pull logs and whether more than one BioScrapper container or proxy target exists.

The Git repository can have v0.1.3a while Portainer continues running an older image. Updating a Git repository does not itself update a Docker image in an already-running container.
