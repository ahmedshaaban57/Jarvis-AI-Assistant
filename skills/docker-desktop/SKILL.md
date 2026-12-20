---
name: docker-desktop
description: Docker on Windows: daemon not running error, Docker Desktop, WSL 2, containers, images, compose, ports, volumes
---

# Docker on Windows (Docker Desktop with the WSL 2 engine)

## Quick answer
- **"error during connect" / "Is the docker daemon running?" / dockerDesktopLinuxEngine:** Docker Desktop isn't running. Start it from the Start menu (or `Start-Process "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"`), wait for "Engine running", then `docker version` must show both Client and Server.
- **Docker Desktop won't start / "WSL 2 installation is incomplete":** `wsl --update`, then `wsl --shutdown` (this stops ALL running WSL distributions, so save work in Kali/Ubuntu first), then start Docker Desktop again. Virtualization must be on (Task Manager > Performance > CPU > Virtualization: Enabled; if not, enable SVM in the BIOS).
- **"port is already allocated" / "bind: address already in use":** another program or container uses that host port. `docker ps` shows containers and their ports; on Windows `Get-NetTCPConnection -LocalPort 8080 -State Listen` shows the program. Change the left side of `-p 8081:80` (host:container).
- **The app runs but the browser can't reach it:** publish the port (`-p 8080:80`), and inside the container the server must listen on `0.0.0.0`, not `127.0.0.1` (Flask: `flask run --host=0.0.0.0`).
- **"no space left on device":** `docker system df` shows usage; `docker image prune` removes dangling images, `docker builder prune` the build cache. `docker system prune -a` removes every unused image too: say so before suggesting it.

## Everyday commands
| Goal | Command |
|---|---|
| Run and remove when done | `docker run --rm -it python:3.12-slim bash` |
| Run in background with a name and port | `docker run -d --name web -p 8080:80 nginx` |
| See running / all containers | `docker ps` / `docker ps -a` |
| Logs (follow) | `docker logs -f web` |
| Shell inside a running container | `docker exec -it web sh` |
| Stop and remove | `docker stop web` then `docker rm web` |
| Build an image from a Dockerfile here | `docker build -t myapp .` |

## Compose (several containers)
`compose.yaml` in the project folder, then `docker compose up -d` (start), `docker compose logs -f`, `docker compose down` (stop; add `-v` only if he wants the named volumes deleted too, which deletes their data). Use `docker compose` (v2, a space), not the old `docker-compose`.

## Files and data
- Bind mount a Windows folder: `-v "${PWD}:/app"` in PowerShell. It's slow for big projects; keeping the project inside the WSL file system (`\\wsl$\Ubuntu\home\...`) is much faster.
- Data that must survive `docker rm` goes in a named volume: `-v pgdata:/var/lib/postgresql/data`.

## A small Python Dockerfile
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "app.py"]
```
Add a `.dockerignore` with `.venv`, `__pycache__`, `.git` so they don't bloat the image.

## Safety
Images from Docker Hub run code: prefer official images (`python`, `nginx`, `postgres`) or verified publishers. Never put passwords in the Dockerfile; pass them with `--env-file .env` and keep `.env` out of git. On the 8 GB laptop, a running Docker Desktop takes RAM: quitting Docker Desktop gives it back (`wsl --shutdown` also works but stops every running WSL distribution).
