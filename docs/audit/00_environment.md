# 00 — Environment snapshot (Phase 0)

Captured: 2026-10-23T14:10:34+02:00 by the main session, before any script was run.

| Item | Value | Evidence (command) |
|---|---|---|
| Python (.venv) | Python 3.14.4 | `.venv/bin/python --version` |
| pip | pip 26.2.1 | `.venv/bin/python -m pip --version` |
| earthengine-api | 1.7.43 | `pip show earthengine-api` |
| geotessera | 0.11.0 | `pip show geotessera` |
| OS | Ubuntu 26.04.1 LTS on WSL2, kernel 6.6.114.1-microsoft-standard-WSL2 | `/etc/os-release`, `uname -r` |
| Free disk on repo filesystem | 901G free of 1007G (/dev/sdd) | `df -h .` |
| git user | name and email configured | `git config user.name/user.email` |

## Sizes (du -sh, du -sb)

| Directory | du -sh | bytes |
|---|---|---|
| data/raw | 5.5G | 5862968410 |
| data/processed | 402M | 421344496 |
| results | 44M | 45076049 |
| outputs | 2.0M | 1983525 |

## Earth Engine credentials
- Exist: yes, at `~/.config/earthengine/credentials` (mode -rw-------). Contents not read.
- `~/.config/gcloud`: does not exist. No `GOOGLE_APPLICATION_CREDENTIALS` / `EE_*` variables in the environment.
- No service-account JSON found in the repo (see secret scan below).

## Secret scan (step 0.3; .venv/ and .git/ excluded; paths only)
- Name-based (`*.json, *credential*, *secret*, *token*, *.pem, *.key, .env*, *service*account*`): `.claude/settings.json` — Claude Code permission config, no secrets (false positive).
- Content-based (`private_key|refresh_token|client_secret|service_account|AIza…|api_key|PRIVATE KEY|ghp_…|sk-…`): `docs/prompts/01_phase0_phase1.md` — the prompt only names these words (false positive).
- Result: no credential files in the repo; nothing secret-specific added to .gitignore.

## Notes
- `docs/audit/00_file_timestamps_original.tsv` excludes .venv/, __pycache__/ and .git/.

## pip freeze (.venv)
```
affine==3.0.1
aiohappyeyeballs==2.7.1
aiohttp==3.14.3
aiosignal==1.4.0
annotated-doc==0.0.5
anywidget==0.11.0
asttokens==3.0.2
attrs==26.1.0
bokeh==3.10.0
bqplot==0.13.1
bqscales==0.3.7
branca==0.8.2
certifi==2026.7.22
cffi==2.1.1
charset-normalizer==3.5.1
click==8.5.0
cloudpickle==3.1.2
comm==0.2.3
contextily==1.7.1
contourpy==1.4.0
cryptography==50.0.1
cycler==0.12.1
dask==2026.8.0
debugpy==1.8.22
decorator==5.3.1
distributed==2026.8.0
donfig==0.8.1.post1
earthengine-api==1.7.43
eerepr==0.1.3
exactextract==0.3.0
executing==2.2.1
folium==0.20.0
fonttools==4.65.0
formulaic==1.2.2
frozenlist==1.8.0
fsspec==2026.7.0
future==1.0.0
geemap==0.38.5
geocoder==1.38.1
geodatasets==2026.5.1
geographiclib==2.1
geopandas==1.1.4
geopy==2.5.0
geotessera==0.11.0
google-api-core==2.37.0
google-api-python-client==2.200.0
google-auth==2.58.0
google-auth-httplib2==0.4.2
google-cloud-core==2.7.0
google-cloud-storage==3.14.1
google-crc32c==1.8.0
google-resumable-media==2.10.2
googleapis-common-protos==1.75.3
httplib2==0.32.0
icechunk==2.2.2
idna==3.19
ImageIO==2.38.0
interface_meta==2.0.1
ipyevents==2.0.4
ipyfilechooser==0.6.0
ipykernel==7.3.0
ipyleaflet==0.20.0
ipython==9.17.1
ipython_pygments_lexers==1.1.1
ipywidgets==8.1.9
jedi==0.20.0
Jinja2==3.1.6
joblib==1.6.0
jupyter-leaflet==0.20.0
jupyter_client==8.10.0
jupyter_core==5.9.1
jupyterlab_widgets==3.0.17
kiwisolver==1.5.1
lazy-loader==0.6
locket==1.0.0
lxml==6.1.3
lz4==4.4.5
markdown-it-py==4.2.0
MarkupSafe==3.0.3
matplotlib==3.11.2
matplotlib-inline==0.2.2
mdurl==0.1.2
mercantile==1.2.1
msgpack==1.2.2
msgspec==0.22.0
multidict==6.9.1
narwhals==2.26.0
nest-asyncio2==1.7.2
networkx==3.7
numcodecs==0.17.0
numpy==2.5.3
obstore==0.11.1
opentelemetry-api==1.44.0
packaging==26.3
pandas==3.0.5
parso==0.8.7
partd==1.4.2
patsy==1.0.3
pcodec==1.0.3
pexpect==4.9.0
pillow==12.3.0
platformdirs==4.11.8
plotly==7.1.0
pooch==1.9.0
prompt_toolkit==3.0.53
propcache==0.5.4
proto-plus==1.28.4
protobuf==7.36.1
psutil==7.2.2
psygnal==0.16.1
ptyprocess==0.7.0
pure_eval==0.2.4
pyarrow==25.0.1
pyasn1==0.6.4
pyasn1_modules==0.4.2
pycparser==3.0
pyflakes==4.0.3
Pygments==2.21.0
pyogrio==0.13.0
pyparsing==3.3.2
pyperclip==1.11.0
pyproj==3.8.0
pyshp==3.1.6
python-box==7.4.1
python-dateutil==2.9.0.post0
PyYAML==6.0.3
pyzmq==27.2.0
rasterio==1.5.2
ratelim==0.1.6
requests==2.34.2
rich==15.0.0
rioxarray==0.23.0
scikit-image==0.26.0
scikit-learn==1.9.1
scipy==1.18.1
scooby==0.12.0
shapely==2.1.2
shellingham==1.5.4
six==1.17.0
sortedcontainers==2.4.0
stack-data==0.6.3
statsmodels==0.15.0
tblib==3.2.2
threadpoolctl==3.7.0
tifffile==2026.9.20
toolz==1.1.0
tornado==6.5.10
traitlets==5.16.1
traittypes==0.2.3
typer==0.27.2
typing_extensions==4.16.0
uritemplate==4.2.0
urllib3==2.8.0
wcwidth==0.8.3
widgetsnbextension==4.0.16
wrapt==2.4.1
xarray==2026.7.0
xee==0.1.2
xyzservices==2026.9.1
yarl==1.25.1
zarr==3.4.0
zarr-cm==0.5.0
zict==3.0.0
```
