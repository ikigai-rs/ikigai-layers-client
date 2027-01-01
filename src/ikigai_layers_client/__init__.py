"""ikigai-layers-client: talk to an ikigai layer door with nothing but Python.

The ``ikigai-layers`` command (:mod:`ikigai_layers_client.cli`) over the QUIC transport of
``ikigai-python[quic]``: make a client certificate, ask the door who you are, say, read and follow
messages, post briefs, issues and files (and save a file back, its digest checked), and offer
and take work in a tuplespace. No Rust toolchain is needed.
"""

__version__ = "0.1.4"
