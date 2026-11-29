# Media Overview — Frontend

Next.js frontend application for physical media tracking with Apple-inspired design language.

## Tech Stack

- **Framework**: Next.js 16 (App Router)
- **Styling**: Tailwind CSS v4, Lucide Icons
- **Animations**: Framer Motion
- **State Management**: Zustand
- **Charts**: Recharts

## Development Setup

```bash
# Install dependencies
npm install

# Start development server
npm run dev
```

Visit `http://localhost:3000`.

## Configuration

`NEXT_PUBLIC_API_URL` defaults to empty: the browser calls `/api/*` on the same origin and Next.js rewrites it to the backend (`INTERNAL_API_URL`, a build-time setting, default `http://media-overview-backend:8000`). Setting `NEXT_PUBLIC_API_URL` makes the browser call the backend directly, which fails without CORS (`CORS_ORIGINS` on the backend).
