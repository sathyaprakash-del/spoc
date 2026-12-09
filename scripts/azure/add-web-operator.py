"""Add one exact IPv4 operator to Nginx; preserves all existing restrictions."""
import ipaddress
import sys
from pathlib import Path

ip=str(ipaddress.IPv4Address(sys.argv[1]))
path=Path('/etc/nginx/sites-available/gradient-ip')
text=path.read_text()
# Normalize an escaped newline left by an interrupted one-line configuration edit.
text=text.replace(';\\n    allow',';\n    allow')
rule='    allow '+ip+';'
if rule not in text.splitlines():
    text=text.replace('    allow 127.0.0.1;',rule+'\n    allow 127.0.0.1;')
path.write_text(text)
print('Exact IPv4 operator configured; run nginx -t before reload')
