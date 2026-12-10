"""Deployment safety boundaries; these tests never contact Azure."""

import io
import json

import pytest

from scripts.azure import postgres_control as control


@pytest.mark.parametrize(
    "vpn",
    [
        "0.0.0.0",
        "255.255.255.255",
        "127.0.0.1",
        "10.0.0.1",
        "::1",
        "8.8.8.8/24",
        "not-an-ip",
        "",
    ],
)
def test_rejects_broad_or_nonpublic_vpn_addresses(vpn):
    with pytest.raises(ValueError):
        control.network_parameters(
            {"vpn_server_ip": vpn, "vmPrivateCidr": "10.91.1.4/32"}
        )


def test_accepts_only_exact_public_vpn_and_single_vm():
    assert control.network_parameters(
        {"vpn_server_ip": "8.8.8.8", "vmPrivateCidr": "10.91.1.4/32"}
    ) == {
        "vpnIPv4": {"value": "8.8.8.8"},
        "vmPrivateCidr": {"value": "10.91.1.4/32"},
    }
    with pytest.raises(ValueError):
        control.network_parameters(
            {"vpn_server_ip": "8.8.8.8", "vmPrivateCidr": "10.91.1.0/24"}
        )


def test_empty_pending_response_does_not_complete_preview(monkeypatch):
    replies = iter(
        [
            b"",
            b'{"status":"Running"}',
            b'{"status":"Succeeded","properties":{"changes":[]}}',
        ]
    )
    monkeypatch.setattr(control.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        control.urllib.request, "urlopen", lambda *_a, **_k: io.BytesIO(next(replies))
    )
    result = control.wait_for_what_if(
        {"status": "Accepted"}, "https://management.azure.com/example", "test-token"
    )
    assert result == {"status": "Succeeded", "properties": {"changes": []}}


def test_invalid_network_config_fails_before_credentials_are_read(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".azure").mkdir()
    (tmp_path / ".azure/network-access.local.json").write_text(
        json.dumps({"vpn_server_ip": "0.0.0.0", "vmPrivateCidr": "10.91.1.4/32"})
    )
    monkeypatch.setattr(control.sys, "argv", ["postgres_control", "deploy"])

    def forbidden_token(*_args):
        pytest.fail(
            "Invalid network configuration must fail before requesting credentials"
        )

    monkeypatch.setattr(control, "token", forbidden_token)
    with pytest.raises(ValueError):
        control.main()
