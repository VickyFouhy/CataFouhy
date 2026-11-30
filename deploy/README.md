# Hosting behind Caddy

These steps put the game on a public HTTPS address on a Linux server (written for Arch Linux;
other distributions need their own package commands). The server needs Python 3.10 or newer.

Replace the placeholders throughout:

| Placeholder | Meaning |
|---|---|
| `<user>` | The Linux user that runs the game |
| `<domain>` | The public address, e.g. `game.example.com` |

The checkout is assumed to be at `/home/<user>/CataFouhy`. If it lives elsewhere, change the
paths in `fattegories.service` as well.

## 1. DNS and router

- Point the domain's DNS A record at your public IPv4 address. If there's an AAAA (IPv6)
  record, it must reach the server too; otherwise remove it.
- Give the server a fixed local IP address in the router's DHCP settings.
- Forward TCP ports **80** and **443** to that address. Don't forward port 5050.
  If the server has a firewall, allow incoming TCP 80 and 443.

## 2. Install packages (as root)

```bash
pacman -Syu --needed caddy python python-pip git
```

## 3. Prepare the game (as `<user>`)

```bash
git clone https://github.com/VickyFouhy/CataFouhy.git /home/<user>/CataFouhy
cd /home/<user>/CataFouhy
python -m venv .venv
.venv/bin/python -m pip install -r requirements-production.txt
```

## 4. Install and start the services (as root)

Fill in the placeholders while installing the two config files. If Caddy already serves other
sites, add the block from `deploy/Caddyfile` to its existing configuration instead of replacing it.

```bash
cd /home/<user>/CataFouhy
sed 's#<user>#YOUR_USER#g' deploy/fattegories.service > /etc/systemd/system/fattegories.service
cp -a /etc/caddy/Caddyfile /etc/caddy/Caddyfile.backup
sed 's#<domain>#YOUR_DOMAIN#g' deploy/Caddyfile > /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
systemctl daemon-reload
systemctl enable --now fattegories
curl --fail --silent --show-error http://127.0.0.1:5050/ -o /dev/null
systemctl enable --now caddy
systemctl reload caddy
systemctl --no-pager --full status fattegories caddy
```

(Replace `YOUR_USER` and `YOUR_DOMAIN` in the two `sed` lines with your real values.)

Caddy obtains and renews the HTTPS certificate, redirects HTTP to HTTPS, and passes the game's
WebSocket connections through. Gunicorn listens only on localhost. Keep **one worker** and
**preload disabled**: rooms live in memory, and the round clock starts inside that worker.

## 5. Check from outside

On a phone with Wi-Fi switched **off**, open `https://<domain>`. Create a room, join it from a
second browser, and start a round. Check that both see updates, that the timer ends the round,
and that refreshing rejoins the same player.

Useful checks on the server:

```bash
curl -I https://<domain>
journalctl -u fattegories -u caddy -n 80 --no-pager
ss -ltnp
```

If localhost works but the public address times out, check port forwarding, the firewall and
DNS. Your router's WAN address must be a real public address (CGNAT needs a different setup).

## Updates

As `<user>`, in `/home/<user>/CataFouhy`:

```bash
git pull --ff-only
.venv/bin/python -m pip install -r requirements-production.txt
```

Then, as root: `systemctl restart fattegories`

Restarts erase active rooms and scores. Both services start automatically after a reboot.

References: [Flask-SocketIO deployment](https://flask-socketio.readthedocs.io/en/latest/deployment.html),
[Caddy HTTPS setup](https://caddyserver.com/docs/quick-starts/https),
[Caddy installation](https://caddyserver.com/docs/install).
