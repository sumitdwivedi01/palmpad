import pytest

from palmpad.protocol import Contact, Frame, ProtocolError, decode_frame, encode_frame


def test_frame_round_trip():
    original = Frame(123456, 1, (Contact(3, 10, 65535), Contact(4, 0, 1, True)), 65535)
    assert decode_frame(encode_frame(original)) == original


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x01\x00\x00",
        b"\x02" + bytes(8),
        b"\x01\x02" + bytes(7) + bytes(6),
        b"\x01\x02" + bytes(7) + bytes(12),  # same id twice
        b"\x01\xff" + bytes(7) + bytes(255 * 6),
    ],
)
def test_bad_frames_are_rejected(data):
    with pytest.raises(ProtocolError):
        decode_frame(data)
