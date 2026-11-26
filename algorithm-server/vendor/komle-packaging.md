# komle packaging

Source: https://github.com/kle043/komle

Commit: `b19530e1979d33c02e5b6e3c25839cc2f210319a`

License: Apache-2.0; original LICENSE is included in the wheel metadata.

The generated WITSML 1.4.1.1 and 2.0 bindings are unchanged. Packaging changes:

- version `0.3` → `0.3+drilling.1`;
- `PyXB==1.2.6` → `pyxb-x==1.2.6.4`;
- `suds-py3==1.4.0.0` → `suds-py3==1.4.5.0`.

Build with `python -m pip wheel <source checkout> --no-deps -w vendor` after applying those three substitutions in setup.py. No network lookup is needed by the generated schema validator at runtime.
