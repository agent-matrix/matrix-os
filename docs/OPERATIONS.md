# Running Matrix OS: the short version

Full details are in the [Space guide](hf-brain-space.md).

## Where things are

| What | Where |
| --- | --- |
| Dashboard | A private Hugging Face Docker Space |
| Tasks, chats, saved servers, list of sources | A Turso database |
| Passages for the knowledge search | A Qdrant cluster |
| Chat answers | The Matrix AI Space |
| AI activity figures | Langfuse |

## Settings of the Space

Set these under Settings → Variables and secrets. The Space restarts after each change. Keep the values out of this repository.

| Name | Needed for |
| --- | --- |
| `MATRIX_BRAIN_IDENTITIES` (secret) | Signing in: who has access, their role and token |
| `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` (secrets) | Keeping data when the Space restarts |
| `QDRANT_URL` (variable), `QDRANT_API_KEY` (secret) | Knowledge |
| `LANGFUSE_BASE_URL` (variable), `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` (secrets) | AI activity |

To sign in, use the `operator` token from `MATRIX_BRAIN_IDENTITIES`.

## Prepare a server for the Terminal tab

Hugging Face lets a Space reach only ports 80, 443 and 8080, so the server must accept SSH on one of them. Port 80 is used below; use 8080 in the same way if 80 is taken. The server's cloud firewall must let that port in. Keep a working SSH window open until the end.

1. Accept only keys, then check that you can still sign in from a second window:

   ```bash
   printf 'PasswordAuthentication no\nChallengeResponseAuthentication no\n' | sudo tee /etc/ssh/sshd_config.d/00-keys-only.conf
   sudo sshd -t && sudo systemctl reload ssh
   sudo sshd -T | grep -i '^passwordauthentication'
   ```

2. See whether a program already uses the port. If it does, visitors from the internet will no longer reach that program:

   ```bash
   sudo ss -Hltnp 'sport = :80'
   ```

3. Forward the port to SSH, now and after every restart:

   ```bash
   sudo tee /etc/systemd/system/ssh-on-80.service >/dev/null <<'UNIT'
   [Unit]
   Description=Accept SSH on port 80 for Matrix OS
   After=network-online.target netfilter-persistent.service docker.service
   Wants=network-online.target
   [Service]
   Type=oneshot
   RemainAfterExit=yes
   ExecStart=/bin/sh -c 'iptables -t nat -C PREROUTING -p tcp --dport 80 -j REDIRECT --to-ports 22 2>/dev/null || iptables -t nat -A PREROUTING -p tcp --dport 80 -j REDIRECT --to-ports 22'
   [Install]
   WantedBy=multi-user.target
   UNIT
   sudo systemctl daemon-reload && sudo systemctl enable --now ssh-on-80
   systemctl is-active ssh-on-80
   ```

   The last line should be `active`.
4. Show the server's identity, then add the server in Terminal and compare the `SHA256` value:

   ```bash
   ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
   ```

To undo the forward:

```bash
sudo systemctl disable ssh-on-80
sudo rm /etc/systemd/system/ssh-on-80.service
sudo iptables -t nat -D PREROUTING -p tcp --dport 80 -j REDIRECT --to-ports 22
```

## Use the knowledge

Add a public GitHub repository, website or page under Knowledge and wait for "Ready". In Chat, tick "Look it up in my knowledge". Press "Read again" when a source has changed. Leave very large repositories out: a source is limited to 20,000 passages.

## Update the dashboard

Merging into `master` does not update the Space. After a merge, upload a clean copy of that commit to it:

```bash
git archive --prefix=matrix-os/ HEAD | tar x -C /tmp
hf upload <owner>/<space> /tmp/matrix-os . --repo-type space
```

## When something fails

| You see | Do this |
| --- | --- |
| The sign-in is refused | Use the `operator` token; check `MATRIX_BRAIN_IDENTITIES` |
| "The task record can't be reached right now. Try again in a minute" | Check the Turso database and its token |
| "No SSH answer" | On the server: `systemctl status ssh-on-80`; then check the cloud firewall |
| "The server's identity has changed" | Do not connect until you know why. After a reinstall, remove the server and add it again |
| "Qdrant can't be reached" | Free clusters are suspended after a week without use: reactivate it in the Qdrant console |
| "Matrix AI is busy" | Wait a minute and send the message again |
