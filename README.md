# antoniopelayo.github.io
Personal website.

URL: https://antoniopelayo.github.io

Custom domain: https://apelayo.com

## Homepage activity grid

Set up the site's virtual environment once with `python3 -m venv venv` and
install requirements with `venv/bin/python -m pip install -r requirements.txt`.

1. Extract Garmin `.fit` files from device, Garmin Connect, or Personal API.
    My working repo is at `~/Desktop/apelayo.com/antoniopelayo.github.io` with
    data at `~/Desktop/data/GARMIN/Activity`.
2. Log backpacking/camping outings in `dev/data/activities.csv`.
3. Run `./bin/update-activity-grid.sh`. It rebuilds and uploads an activity
    JSON to the public `site-data` Supabase Storage bucket, which the homepage
    reads from.
4. To locally test the activity grid run `./bin/local-server.sh` as browsers
    block JavaScript `fetch()` and data wont populate correctly. View the site
    locally at `http://localhost:8000`.