<p align="center"><strong>pagewatch</strong> monitors web pages and classified listings for new items and price drops.</p>

<p align="center">
  <img src="assets/preview.png" alt="pagewatch terminal preview" width="80%" />
</p>

## Quickstart

```sh
pip install -r requirements.txt
python3 refresh_monitor.py -p <profile>
```

Each profile reads its target URLs and filters from `pages/<profile>/config.json`.
