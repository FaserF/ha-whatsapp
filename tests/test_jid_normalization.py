from ha_stubs import _build_ha_stub_modules

_build_ha_stub_modules()

from custom_components.whatsapp.api import WhatsAppApiClient  # noqa: E402


def test_jid_normalization() -> None:
    """Test JID normalization logic."""
    client = WhatsAppApiClient(host="http://localhost:8066")

    # Phone numbers
    assert client.ensure_jid("49123456789") == "49123456789@s.whatsapp.net"
    assert client.ensure_jid("+49123456789") == "49123456789@s.whatsapp.net"
    assert client.ensure_jid("  49123456789  ") == "49123456789@s.whatsapp.net"
    assert client.ensure_jid("0151 12345678") == "015112345678@s.whatsapp.net"
    assert client.ensure_jid("+49 (0)151 12345678") == "4915112345678@s.whatsapp.net"
    assert client.ensure_jid("+49-151-12345678") == "4915112345678@s.whatsapp.net"
    assert client.ensure_jid("+49 151 1234 5678") == "4915112345678@s.whatsapp.net"

    # Groups
    assert client.ensure_jid("12345-6789") == "12345-6789@g.us"
    assert client.ensure_jid("12345-6789@g.us") == "12345-6789@g.us"

    # Full JIDs
    full_jid = "49123456789@s.whatsapp.net"
    assert client.ensure_jid(full_jid) == full_jid
    assert client.ensure_jid("something@lid") == "something@lid"

    # Empty
    assert client.ensure_jid("") == ""
    assert client.ensure_jid(None) is None


def test_get_admin_jid_preserves_lid_and_group_domains() -> None:
    """Admin JID resolution must preserve @lid, @g.us, and @s.whatsapp.net domains."""
    client = WhatsAppApiClient(host="http://localhost:8066")

    client.stats = {"admin_numbers": ["123456789012345@lid"]}
    assert client.get_admin_jid() == "123456789012345@lid"

    client.stats = {"admin_numbers": ["123456789012345:4@lid"]}
    assert client.get_admin_jid() == "123456789012345@lid"

    client.stats = {"admin_numbers": ["12345-6789@g.us"]}
    assert client.get_admin_jid() == "12345-6789@g.us"

    client.stats = {"admin_numbers": ["+49 151 12345678"]}
    assert client.get_admin_jid() == "4915112345678@s.whatsapp.net"

    client.stats = {"admin_numbers": ""}
    assert client.get_admin_jid() is None
