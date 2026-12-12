# Long Narde AI

A web app where you can play Long Narde and watch three AI algorithms make their moves: Expectiminimax, Expectiminimax with pruning, and Monte Carlo Tree Search.

## What you need

- **Python 3.10 or newer.** Nothing else to install.
- Check your version with `python3 --version` (on Windows: `python --version`).
- If you don't have Python, download it from [python.org](https://www.python.org/downloads/).

## How to run

### Mac and Linux

1. Open **Terminal**.
2. Go to the project folder:
   ```
   cd path/to/Long-Narde-AI
   ```
3. Start the app:
   ```
   python3 run.py
   ```
4. The app opens in your browser. If it doesn't, go to **http://127.0.0.1:8765**

### Windows

1. Open **Command Prompt** or **PowerShell**.
2. Go to the project folder:
   ```
   cd path\to\Long-Narde-AI
   ```
3. Start the app:
   ```
   python run.py
   ```
   If that doesn't work, try `py run.py`.
4. The app opens in your browser. If it doesn't, go to **http://127.0.0.1:8765**

## How to stop

Click the terminal window and press **Ctrl + C**.

## If something goes wrong

- **"Address already in use"**: the app is already running somewhere. Use that window, or start the app on another port:
  ```
  python3 run.py --port 8800
  ```
  Then open http://127.0.0.1:8800
- **"needs Python 3.10 or newer"**: install a newer Python from python.org.

## Run the tests (optional)

```
python3 -m unittest discover -s tests
```

On Windows, use `python` instead of `python3`.
