# portfolio_analyzer

A Streamlit app that grades how diversified a portfolio is and suggests what-if swaps.

**[Why I built PortfolioScope](motivation.md)** · [Try the live app](https://portfolioanalyzersimple.streamlit.app/)

```
pip install -r requirements.txt
streamlit run portfolio_analyzer_simple.py
```

## Running the tests

`pip install -r requirements-dev.txt`, then run `python -m pytest -q` from this folder. The tests use made-up prices and fake Yahoo/AI answers, so they work offline and finish in under a minute. `./deploy.sh` runs them before every push and stops if any fail.

## Reading brokerage files with an open AI model

The CSV upload first uses a built-in reader. Everything it recognizes is kept. Only the rows it can't place are sent to an open-weight LLM (or the whole file, if the layout can't be read at all), and an AI answer is used only when its name and numbers match one of those rows. This helps with 401(k) and 529 trust funds that have no ticker, money-market cash, broker marks like `NFLX@`, and other unusual layouts. Untick **Use AI to help with unclear rows** to leave them for you to review instead. After an upload, **Where each row ended up** lists what imported directly, what used a stand-in and what needs review. Funds with no ticker are analyzed as a similar public fund (for example, a US bond index trust as BND). Their dollar value is estimated from the units in the file and the AI's best guess of the price per unit, and you can adjust the shares in the table afterwards.

Any OpenAI-compatible endpoint works. Settings come from Streamlit secrets or environment variables:

| Setting | Default | |
|---|---|---|
| `LLM_API_KEY` | none | Required for hosted services. Without it the AI option is hidden. |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` | e.g. `http://localhost:11434/v1` for Ollama, `https://openrouter.ai/api/v1`, `https://router.huggingface.co/v1` |
| `LLM_MODEL` | `qwen/qwen3-32b` | Any model the service offers, e.g. `qwen2.5:14b` on Ollama. If the service doesn't have it, the app picks one from the service's model list (Qwen first, then Llama, GPT-OSS…). |

**Streamlit Community Cloud:** Cloud apps can't run a model themselves. Get a free key at [console.groq.com](https://console.groq.com) and add it under the app's **Settings → Secrets**:

```toml
LLM_API_KEY = "gsk_..."
```

**On your own computer:** run `ollama pull qwen2.5:14b`, then put these in `.streamlit/secrets.toml` (this file is gitignored):

```toml
LLM_BASE_URL = "http://localhost:11434/v1"
LLM_MODEL = "qwen2.5:14b"
```

When the AI is hosted, the unclear rows (or the whole file, if its layout can't be read) are sent to that service. With Ollama, nothing leaves your machine.
