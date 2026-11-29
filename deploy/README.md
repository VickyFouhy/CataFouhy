# Hosting on lumineers

Public address: **https://casa.graphsandpolynomials.xyz**.
These commands assume Arch Linux, user `ari`, and the checkout at
`/home/ari/CataFouhy`. The production server needs Python 3.10 or newer.
If the checkout lives elsewhere, edit both paths in `fattegories.service`.

## 1. DNS and router

The existing DDNS A record for `casa.graphsandpolynomials.xyz` must point to the
router's public IPv4 address. No further Porkbun record is needed for this name.
If there is an AAAA record, it must also reach lumineers over IPv6; remove a stale
AAAA record if IPv6 is not configured.

Reserve `192.168.0.11` for lumineers in the router's DHCP settings. Create two
separate port-forward rules:

| Protocol | External start/end | Internal IP | Internal start/end |
| --- | --- | --- | --- |
| TCP | 80 / 80 | 192.168.0.11 | 80 / 80 |
| TCP | 443 / 443 | 192.168.0.11 | 443 / 443 |

Leave the SSH forwarding rule in place. Do not forward port 5050. If a host
firewall is enabled, it must allow incoming TCP 80 and 443 as well.

## 2. Install packages (root shell)

`ari` currently cannot use sudo. Enter a root shell with `su -`, then run:

```bash
pacman -Syu --needed caddy python python-pip git
```

## 3. Prepare the game (ari's shell)

Exit the root shell with `exit`. Clone the repository to the expected path if
this is the first deployment:

```bash
git clone git@github.com:VickyFouhy/CataFouhy.git /home/ari/CataFouhy
cd /home/ari/CataFouhy
```

If the checkout already exists, use `cd /home/ari/CataFouhy` and `git pull --ff-only`
instead. The deployment changes must first be committed and pushed from the
development machine.

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements-production.txt
```

## 4. Install and start the services (root shell)

Enter `su -` again. The following installs a fresh Caddy configuration; if Caddy
already serves other sites, add the block from `deploy/Caddyfile` to its existing
configuration instead of replacing it.

```bash
install -m 644 /home/ari/CataFouhy/deploy/fattegories.service /etc/systemd/system/fattegories.service
cp -a /etc/caddy/Caddyfile /etc/caddy/Caddyfile.before-fattegories
install -m 644 /home/ari/CataFouhy/deploy/Caddyfile /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
systemctl daemon-reload
systemctl enable --now fattegories
curl --fail --silent --show-error http://127.0.0.1:5050/ -o /dev/null
systemctl enable --now caddy
systemctl reload caddy
systemctl --no-pager --full status fattegories caddy
```

Caddy obtains and renews the certificate and redirects HTTP to HTTPS. Its
reverse proxy also carries Socket.IO WebSocket connections. Gunicorn binds only
to localhost. Keep **one worker** and **preload disabled**: rooms live in memory,
and the round clock starts inside that worker.

## 5. Check from outside the home network

On a phone with Wi-Fi switched **off**, open
`https://casa.graphsandpolynomials.xyz`. Create a room, join it from a second
browser, and start a round. Check that both browsers see updates, that the timer
ends the round, and that refreshing rejoins the same player.

Useful checks on lumineers:

```bash
curl -I http://casa.graphsandpolynomials.xyz
curl -I https://casa.graphsandpolynomials.xyz
journalctl -u fattegories -u caddy -n 80 --no-pager
ss -ltnp
```

If localhost works but the public URL times out, check router forwarding, the
host firewall, and DNS. The router's WAN address must be a public address; CGNAT
or a second router upstream needs a different setup. Testing from mobile data
avoids problems with routers that cannot loop back to their own public address.

## Updates

As `ari`, in `/home/ari/CataFouhy`:

```bash
git pull --ff-only
.venv/bin/python -m pip install -r requirements-production.txt
```

Then, as root:

```bash
systemctl restart fattegories
```

Restarts and deployments erase active rooms and scores. Both services start
automatically after a reboot.

References: [Flask-SocketIO deployment](https://flask-socketio.readthedocs.io/en/latest/deployment.html),
[Caddy HTTPS setup](https://caddyserver.com/docs/quick-starts/https), and
[Caddy installation](https://caddyserver.com/docs/install).
