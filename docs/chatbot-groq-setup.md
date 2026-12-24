# Groq chatbot setup

For a locally run backend, set `GROQ_API_KEY` in `backend/.env`. For Docker Compose, set it in the project root `.env` so Compose passes it to the backend:

```dotenv
GROQ_API_KEY=your_groq_api_key
```

The backend uses Groq's OpenAI-compatible endpoint at `https://api.groq.com/openai/v1` and defaults to `openai/gpt-oss-20b`. `AI_CHAT_MODEL` can select another model supported by Groq. Restart the backend after changing the key.

The deployed Lightsail app reads provider settings from `/opt/equisense/provider.env`; `backend/.env` on your computer does not automatically update AWS. After you add the key locally, deploy it to the Lightsail environment and recreate the app container.

Keep the key on the server; do not put it in the frontend or commit `.env` files. The assistant sends the current conversation and, when relevant, the user's latest saved research report to Groq. Stock-specific answers are instructed to stay within that report.
