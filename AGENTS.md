# Project workflow

- Single-file app: everything lives in `index.html` (inline CSS/JS, WebGL1, GLSL ES 1.0, RGBA8 only). No build step.
- Commit and push completed changes to `main`. Never commit secrets.
- Owner prefers minimal questions: make reasonable assumptions and proceed.

## Deploy (Netlify)

Production: https://fogvision.in/ (custom domain, DNS at GoDaddy: A @ 75.2.60.5, CNAME www fog-vision.netlify.app) and https://fog-vision.netlify.app/ (Netlify site `fog-vision`, id `44c31011-bbbd-42de-a104-db41c74b0a61`).
A Netlify token is saved as a network secret for `api.netlify.com` in the cloud environment; send `Authorization: Bearer proxy-injected` and the proxy injects the real token.

    zip -q /tmp/site.zip index.html README.md LICENSE paper/fog-vision-paper.pdf
    curl -sS -X POST https://api.netlify.com/api/v1/sites/44c31011-bbbd-42de-a104-db41c74b0a61/deploys \
      -H "Authorization: Bearer proxy-injected" -H "Content-Type: application/zip" --data-binary @/tmp/site.zip

Poll `GET /api/v1/deploys/<id>` until `state` is `ready`, then load the live site in headless Chromium
with a test photo (the "test with a photo" button) and confirm there are no console errors.

## Paper

`paper/` holds the technical report. Never put invented, synthetic or simulated results in it as if they were
measurements: rendered images are for illustration only and must be labelled as such. Cartoon mode stays out of it.
Figures use the real, openly licensed photographs in `paper/photos`; keep `CREDITS.md` and the credits in the paper up to date.
