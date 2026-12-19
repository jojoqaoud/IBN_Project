# IBN Dashboard (Member 5)

This is an **add-on dashboard folder**. It does not overwrite or modify the team's Python modules.

## Add it to the project
1. Extract `IBN_Dashboard.zip`.
2. Copy the `dashboard` folder into the main project folder, beside `api.py` and `backend.py`.
3. The final layout should include:
   - `api.py`
   - `backend.py`
   - `start_all.sh`
   - `dashboard/index.html`
   - `dashboard/static/style.css`
   - `dashboard/static/app.js`

## Run it
The project backend must be running first (the dashboard calls `http://127.0.0.1:8000`).

Open a **new Ubuntu Terminal** in the project root and run:
```bash
cd ~/Downloads/IBN_Project-main
python3 -m http.server 5500 --directory dashboard
```
If your extracted project folder has a different name or location, adjust only the `cd` path.

Then open Firefox in Ubuntu and visit:
`http://127.0.0.1:5500`

## Important
- This UI expects the project's existing backend endpoints: `/health`, `/topology`, `/intents`, `/flows`, `/command`, and `DELETE /intents/<id>`.
- It does not start Mininet/Ryu by itself. Start the team's full stack using the project's `start_all.sh` instructions first.
- The dashboard is a static front end; it does not replace the translator, validator, compiler, verifier, or backend.
- If you open the dashboard on a different machine/browser, change `API` in `static/app.js` to the backend's reachable address.
