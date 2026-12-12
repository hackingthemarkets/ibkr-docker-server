# IB Gateway in Docker

A small starter for running **paper** IB Gateway on a Linux server, using the
community-maintained
[`gnzsnz/ib-gateway`](https://github.com/gnzsnz/ib-gateway-docker) image. This
project is not affiliated with or supported by Interactive Brokers.

The API and VNC ports are bound to `127.0.0.1`, so they can only be reached from
the server itself or through an SSH tunnel. Port 22 is the only port that should
be open to the internet.

| File | Purpose |
|---|---|
| `compose.yml` | Runs IB Gateway |
| `.env.example` | Template for the non-secret settings |
| `connect.py` | Tests the API connection |
| `quote.py` | Tests real-time market data |
| `scripts/gateway_watchdog.py` | Checks Gateway and restarts it when it's stuck |
| `deploy/gateway-watchdog/` | Installs the watchdog as a system service |
| `deploy/dashboard/` | The finished trading dashboard from the Stocks in Play series |

## Start Gateway on the server

These steps assume Docker is installed. Get the code:

```bash
sudo apt-get install -y git python3-venv
git clone https://github.com/hackingthemarkets/ibkr-docker-server.git
cd ibkr-docker-server
```

Keep your settings outside this repository so that credentials never sit in a
Git checkout:

```bash
mkdir -p ~/ibkr-stack/secrets
chmod 700 ~/ibkr-stack/secrets
cp compose.yml ~/ibkr-stack/
install -m 600 .env.example ~/ibkr-stack/.env
cd ~/ibkr-stack

install -m 600 /dev/null secrets/tws_password.txt
install -m 600 /dev/null secrets/vnc_password.txt
nano secrets/tws_password.txt   # your IBKR paper password only
nano secrets/vnc_password.txt   # a long, unique VNC password
nano .env                       # set TWS_USERID to your paper username

sudo docker compose up -d
sudo ss -lntp | grep -E '4002|5900'   # both should start with 127.0.0.1
```

Never commit `.env` or `secrets/`, and never open ports 4002 or 5900 to the
internet.

## View Gateway over VNC

On your own computer, open a tunnel and leave it running:

```bash
ssh -N -L 15900:127.0.0.1:5900 trader@YOUR_SERVER_IP
```

- **macOS:** press `Cmd+K` in Finder and enter `vnc://127.0.0.1:15900`.
- **Windows:** install a VNC viewer such as TigerVNC and connect to
  `127.0.0.1:15900`.

When asked for a password, use the one in `secrets/vnc_password.txt`, not your
SSH or IBKR password.

## Test the API

Use Python 3.12 or 3.13.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

On Windows, the Python path is `.venv\Scripts\python`.

**On the server**, the scripts connect to Gateway on port 4002 by default:

```bash
.venv/bin/python connect.py
.venv/bin/python quote.py
```

**From your own computer**, open a second tunnel and leave it running:

```bash
ssh -N -L 14002:127.0.0.1:4002 trader@YOUR_SERVER_IP
```

Then run the tests in another terminal:

```bash
IBKR_PORT=14002 .venv/bin/python connect.py
IBKR_PORT=14002 .venv/bin/python quote.py
```

In PowerShell, set the port first:

```powershell
$env:IBKR_PORT = "14002"
.venv\Scripts\python connect.py
.venv\Scripts\python quote.py
```

To test paper TWS on your own computer instead, set `IBKR_PORT` to `7497`.

## Keep Gateway healthy

A running container doesn't mean Gateway is usable. The watchdog connects
through the API once a minute, and it checks that it can resolve a contract and
read account data. After repeated failures, it restarts Gateway, with limits so
that it can't restart in an endless loop.

Test one probe first. It doesn't change anything:

```bash
.venv/bin/python scripts/gateway_watchdog.py --probe-only
```

Then install the service:

```bash
sudo deploy/gateway-watchdog/install.sh
sudo systemctl status ibkr-gateway-watchdog
sudo journalctl -u ibkr-gateway-watchdog -f
```

The installer automatically recognizes a repository environment named either
`.venv` or `venv`. Set `IBKR_WATCHDOG_PYTHON` only if you keep Python somewhere
else.

The installer adds a sudo rule that lets your user run one fixed restart script
and nothing else. Settings are in `/etc/default/ibkr-gateway-watchdog`. After
changing them, run `sudo systemctl restart ibkr-gateway-watchdog`.

The current status is stored at `/var/lib/ibkr-gateway-watchdog/state.json`:

```bash
sudo cat /var/lib/ibkr-gateway-watchdog/state.json
```

This service watches Gateway only. It doesn't send alerts; problems go to the
system journal.

The watchdog can't complete a login or 2FA prompt for you. If Gateway is waiting
for one, open it over VNC.

To run the tests:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests
```

## Upgrade Gateway

The image version in `compose.yml` is pinned so that it only changes when you
choose. Don't use the download link in Gateway's upgrade popup. Instead, choose a
new version from the project's
[releases](https://github.com/gnzsnz/ib-gateway-docker/releases), change the tag
in `~/ibkr-stack/compose.yml`, and run this outside market hours:

```bash
cd ~/ibkr-stack
sudo docker compose pull
sudo docker compose up -d
```

Gateway's settings live in the `gateway-settings` Docker volume, so they carry
over. Afterward, run `connect.py` again.

## Safety

This setup is for paper trading, and `compose.yml` fixes `TRADING_MODE` to
`paper`. The API accepts paper orders, because `READ_ONLY_API` is set to `no` in
`.env`. Set it to `yes` and recreate the container if you want to block orders.
The API port is only reachable from the server, so anything running there can
place paper orders. This project is for education and isn't investment advice.

Licensed under the [MIT License](LICENSE).
