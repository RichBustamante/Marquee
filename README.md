# Marquee

A self-hosted **media request manager** for your home network. People sign in, search for a **book (ebook or audiobook), movie or show**, choose the right cover, and send a request. An admin works through the queue, marks each request **In progress**, **Fulfilled** or **Declined**, and can leave a note that the requester sees.

![All requests (admin view)](docs/screenshots/02-admin-requests.png)

<sub>The screenshots use placeholder poster art because the build sandbox had no internet access. In real use, posters come from TMDB through Jellyseerr and book covers come from Chaptarr's metadata source.</sub>

## Features

- **Two roles.** Admins manage users and every request. Users see and manage only their own requests. There is no self-signup: only an admin can create accounts.
- **Title lookup with pictures, from your own servers.** As you type, the app searches for matching titles and shows their covers or posters:
  | Type                  | Looked up in                                        |
  |-----------------------|-----------------------------------------------------|
  | Movies and shows      | [Jellyseerr](https://github.com/seerr-team/seerr)   |
  | Ebooks and audiobooks | [Chaptarr](https://github.com/Chaptarr/chaptarr)    |

  Marquee only reads from these services to look titles up; it doesn't create requests in them. The API keys stay on the server and are never sent to browsers. If a service isn't configured, is down or can't find the title, people can enter it by hand and paste an image URL.
- **Ebook or audiobook.** Every book request says which format is wanted. Pick the format above the search box, and change it in the request dialog if needed. The ebook and the audiobook of the same title are separate requests, and the format shows on each request card. Admins can change the format of a request.
- **Status workflow.** Requests move through *Pending → In progress → Fulfilled / Declined*. Each request has a note from the admin and notes from the requester, such as the format, edition or season they want.
- **Search, filters and sorting.** Search across title, author, director or network, and notes. You can filter by more than one type and status at once. Admins can also filter by requester. Sort by newest, oldest, recently updated, title or release year. Filters are kept in the URL, so you can bookmark or share a filtered view.
- **Status counts.** Clickable tiles show how many requests have each status, and each type filter shows its own count.
- **Duplicate protection.** The app rejects a request for a title that someone has already asked for, unless the earlier request was declined. Users only see whether the title was requested by them or by someone else; they don't see other people's requests.
- **Account security.** Passwords are hashed with bcrypt. Sessions use HttpOnly, SameSite=Strict cookies, and bearer tokens also work for scripts. Repeated failed logins are locked out by IP and by username. Changing or resetting a password, or disabling an account, signs that user out on every device. The app also stops an admin from removing the last admin account.
- **Single container.** The FastAPI backend serves both the API and the built React app. Data is stored in SQLite on a Docker volume.

| Request detail (admin) | Search with covers | User view of a fulfilled request |
|---|---|---|
| ![](docs/screenshots/03-admin-detail.png) | ![](docs/screenshots/05-new-request.png) | ![](docs/screenshots/06-user-fulfilled.png) |

| User management | Login | Mobile |
|---|---|---|
| ![](docs/screenshots/04-users.png) | ![](docs/screenshots/01-login.png) | ![](docs/screenshots/07-mobile.png) |

## Quick start (Docker)

```bash
git clone <your-repo-url> marquee && cd marquee
cp .env.example .env          # set the Jellyseerr and Chaptarr URLs and API keys, optionally MRM_ADMIN_PASSWORD
docker compose up -d --build
```

Open `http://<server-ip>:8000` from any device on your network.

**First login:** if you set `MRM_ADMIN_PASSWORD`, sign in as `admin` with that password. If you didn't, Marquee generates a password the first time it starts and prints it to the log:

```bash
docker compose logs marquee | grep -A3 "Created admin"
```

After signing in, change the password from the **Account** page, then add users from **Users**.

### Connecting Jellyseerr and Chaptarr

Set these in `.env` and restart the container:

```bash
MRM_JELLYSEERR_URL=http://jellyseerr:5055      # Jellyseerr: Settings → General → API Key
MRM_JELLYSEERR_API_KEY=…
MRM_CHAPTARR_URL=http://chaptarr:8789          # Chaptarr: Settings → General → Security → API Key
MRM_CHAPTARR_API_KEY=…
```

The URLs must be reachable from inside the Marquee container. If the services run in other Compose projects, put Marquee on the same Docker network, or use the host's LAN address (e.g. `http://192.168.1.10:5055`). `GET /api/search/providers` shows which lookups are configured.

Some Chaptarr versions return no results when a lookup is limited to ebooks. Marquee then repeats the lookup without the format, so ebook searches still work; the format the user picked is kept on the request.

### Exposing it on your network

- **LAN only:** the default compose file publishes port `8000` on every interface. To limit access to one interface, use `"192.168.1.10:8000:8000"`.
- **Behind a reverse proxy with HTTPS** (Caddy, Traefik, nginx, Nginx Proxy Manager): send traffic to `marquee:8000` and set `MRM_COOKIE_SECURE=true`. The container already trusts `X-Forwarded-*` headers, so login rate limiting sees the real client IP. With Caddy, the whole setup is:
  ```
  requests.example.home {
      reverse_proxy marquee:8000
  }
  ```
- Don't expose it directly to the public internet without HTTPS.

## Configuration

All settings are environment variables prefixed with `MRM_` (see [`.env.example`](.env.example)).

| Variable | Default | Description |
|---|---|---|
| `MRM_ADMIN_USERNAME` | `admin` | Username for the first admin. Only used when the database is empty. |
| `MRM_ADMIN_PASSWORD` | *(generated)* | Password for the first admin. If empty, a random one is printed to the log. |
| `MRM_JELLYSEERR_URL` | *(empty)* | Base URL of your Jellyseerr server, used to look up movies and shows. |
| `MRM_JELLYSEERR_API_KEY` | *(empty)* | Jellyseerr API key. |
| `MRM_CHAPTARR_URL` | *(empty)* | Base URL of your Chaptarr server, used to look up ebooks and audiobooks. |
| `MRM_CHAPTARR_API_KEY` | *(empty)* | Chaptarr API key. |
| `MRM_COOKIE_SECURE` | `false` | Set to `true` when served over HTTPS. |
| `MRM_TOKEN_EXPIRE_MINUTES` | `10080` | How long a session lasts (7 days). |
| `MRM_LOGIN_MAX_ATTEMPTS` | `5` | Failed logins allowed per window, per IP and per username. |
| `MRM_LOGIN_WINDOW_SECONDS` | `300` | Length of the lockout window. |
| `MRM_SECRET_KEY` | *(generated)* | Key that signs session tokens. If empty, one is generated and saved to `MRM_SECRET_KEY_FILE`. |
| `MRM_SECRET_KEY_FILE` | `/data/secret.key` | Where the generated key is stored. |
| `MRM_DATABASE_URL` | `sqlite:////data/marquee.db` | Any SQLAlchemy URL. SQLite is the tested option. |
| `MRM_METADATA_TIMEOUT` | `8.0` | Timeout in seconds for title lookups. |
| `MRM_STATIC_DIR` | `/app/static` | Folder holding the built frontend. Leave empty to run the API only. |

## Roles and permissions

| Action | User | Admin |
|---|:-:|:-:|
| Search titles and create requests | ✓ | ✓ |
| See requests | own only | all |
| Edit notes on a request | own, while pending | ✓ |
| Cancel or delete a request | own, while pending | ✓ |
| Change status, write admin note, fix title/year/image | | ✓ |
| Create, promote, disable or delete users; reset passwords | | ✓ |
| Change own password | ✓ | ✓ |

## API

The interactive docs are at `/docs` (Swagger) and `/redoc`. Main endpoints:

```
POST   /api/auth/login              {username, password} → sets cookie, returns {user, access_token}
POST   /api/auth/logout
GET    /api/auth/me
POST   /api/auth/change-password    {current_password, new_password}

GET    /api/search?type=movie&q=…   title lookup with poster URLs (books: &format=ebook|audiobook)
GET    /api/search/providers        lookup service per type, or null if not configured
GET    /api/requests                ?media_type=book&media_type=show&status=pending&q=…&user_id=…&sort=newest|oldest|updated|title|year&page=1&page_size=24
GET    /api/requests/stats          counts by status and by type
POST   /api/requests                {media_type, book_format (books: ebook|audiobook), title, year?, creator?, poster_url?, notes?, source?, external_id?}
GET    /api/requests/{id}
PATCH  /api/requests/{id}           admin: {status, admin_note, title, year, creator, poster_url, book_format}; owner: {notes}
DELETE /api/requests/{id}

GET    /api/users                   admin only
POST   /api/users                   {username, password, is_admin}
PATCH  /api/users/{id}              {is_admin?, is_active?, password?}
DELETE /api/users/{id}
```

For scripts, send `Authorization: Bearer <access_token>` instead of the cookie. For example, to list fulfilled requests:

```bash
TOKEN=$(curl -s -H 'Content-Type: application/json' -d '{"username":"admin","password":"…"}' \
  http://server:8000/api/auth/login | jq -r .access_token)
curl -s -H "Authorization: Bearer $TOKEN" "http://server:8000/api/requests?status=fulfilled"
```

## Development

Requirements: Python 3.11+ and Node 20+.

```bash
make install        # pip install -e backend[dev] + npm ci
make dev-backend    # API on :8000 (admin password: changeme123 unless MRM_ADMIN_PASSWORD is set)
make dev-frontend   # Vite on :5173, proxies /api to :8000
make test           # pytest (50 tests) + vitest (12 tests)
make lint           # ruff + tsc
```

The tests never call the real lookup services: they replace them with recorded JSON fixtures in `backend/tests/fixtures/`.

### Project layout

```
backend/
  app/
    main.py          app factory, first-run admin, SPA serving, security headers
    config.py        MRM_* settings
    models.py        User, MediaRequest (SQLAlchemy 2.0)
    schemas.py       Pydantic request/response models and validation
    security.py      bcrypt, JWT, persisted secret key, login rate limiter
    metadata.py      Jellyseerr and Chaptarr lookup clients
    deps.py          DB session, current user, admin guard
    routers/         auth, users, requests, search
  tests/             pytest suite + provider fixtures
frontend/
  src/
    pages/           Login, Requests, NewRequest, Users, Account
    components/      Layout, RequestDetail, shared UI (Poster, StatusBadge, Modal…)
    lib/             API client, auth context, filter/URL helpers, types
Dockerfile           multi-stage: builds the frontend, then runs it on python:3.12-slim
docker-compose.yml
.github/workflows/ci.yml   lint, tests, frontend build, Docker build + smoke test
```

## Design decisions and assumptions

- **Users only see their own requests.** This keeps one person's requests private from the rest of the household. Duplicate protection still stops two people from requesting the same title.
- **Covers are linked, not downloaded.** The app stores each image's URL and the browser loads it straight from the provider, with `no-referrer`. Devices therefore need internet access to show covers. If an image fails to load, the app shows a placeholder with the type icon and title.
- **SQLite and `create_all`.** For a home service, one SQLite file in WAL mode is plenty, and backing it up is just copying the volume. There is no Alembic migration history yet. Columns added since the first release (currently `book_format`) are added to an existing database on startup; book requests made before that have no format and are shown as "Book". For bigger schema changes, add Alembic.
- **Declined requests can be made again.** Requests that are pending, in progress or fulfilled count as duplicates. Declined ones don't.
- **Usernames are case-insensitive** and saved in lowercase.

## Backup

```bash
docker compose stop marquee
docker run --rm -v marquee_marquee-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/marquee-$(date +%F).tgz -C /data .
docker compose start marquee
```

## License

MIT
