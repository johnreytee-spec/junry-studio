# Friend copies

studio1 to studio5 are separate copies for Junry's friends: https://studioN.srv2162967.hstgr.cloud
Each has its own data volume (password, face, keys, Telegram, Buffer, videos). Nothing is shared with junry-studio.

- Never deploy a friend copy with "Compose from URL": hPanel then uses the repo's root docker-compose.yml,
  whose router is junry-studio, and Traefik splits Junry's own site between the two containers.
- They run the image the main project builds (junry-studio-app:latest). After a main deploy, open each studio with Manage, then press Deploy (the Update menu item does not pick up the new image).
- The first-open setup code is in each container's log ("SETUP CODE").
