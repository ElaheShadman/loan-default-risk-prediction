# Loan Officer Portal

React and Vite frontend for the Flask API. See the repository README for Python setup.

```bash
npm ci
npm run dev
```

Open http://localhost:5173 with Flask running on http://127.0.0.1:5001. Vite proxies `/api` requests to Flask.

`npm run build` creates `dist/`, which Flask serves at http://127.0.0.1:5001. Generated files and `node_modules/` are ignored by Git.

`npm test` checks DTI calculations. `npm run lint` checks source files. The backend tests also check each example's advertised decision against the saved model. Thresholds displayed in the result come from the API, using the same metadata as the decision logic.
