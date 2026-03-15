# Frontend Setup Instructions

## Prerequisites

Before setting up the Next.js frontend, ensure you have the following installed:

1. **Node.js** (v18 or higher) - [Download from nodejs.org](https://nodejs.org/)
2. **npm** (comes with Node.js) or **yarn** as an alternative package manager

## Setup Steps

### 1. Install Dependencies

Navigate to the frontend directory and install all required packages:

```bash
cd frontend
npm install
```

Or if you prefer yarn:

```bash
cd frontend
yarn install
```

### 2. Configure Environment Variables

Create a `.env.local` file in the frontend directory:

```bash
cp .env.example .env.local
```

Edit `.env.local` and set the backend API URL:

```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

### 3. Verify Installation

Check that the setup is complete by running the development server:

```bash
npm run dev
```

The application should start on `http://localhost:3000`

### 4. Build for Production (Optional)

To create a production build:

```bash
npm run build
npm start
```

## What's Already Configured

✅ **Next.js 14.1.0** - Latest stable version with App Router
✅ **TypeScript** - Full type safety with strict mode enabled
✅ **Tailwind CSS 3.4.1** - Utility-first CSS framework
✅ **PostCSS & Autoprefixer** - CSS processing pipeline
✅ **ESLint** - Code quality and consistency

### Additional Dependencies Included

- **axios** - HTTP client for API requests
- **react-query** - Data fetching and caching
- **zustand** - State management
- **react-hook-form** - Form handling with validation
- **zod** - Schema validation
- **date-fns** - Date manipulation
- **qrcode.react** - QR code generation
- **lucide-react** - Icon library

## Project Structure

```
frontend/
├── src/
│   ├── app/              # Next.js App Router pages
│   │   ├── globals.css   # Global styles with Tailwind directives
│   │   ├── layout.tsx    # Root layout component
│   │   └── page.tsx      # Home page
│   ├── lib/              # Utility functions
│   │   └── api.ts        # API client configuration
│   └── types/            # TypeScript type definitions
│       └── index.ts      # Shared types
├── public/               # Static assets
├── .env.example          # Environment variable template
├── next.config.js        # Next.js configuration
├── tailwind.config.ts    # Tailwind CSS configuration
├── postcss.config.js     # PostCSS configuration
├── tsconfig.json         # TypeScript configuration
└── package.json          # Dependencies and scripts
```

## Configuration Details

### TypeScript Configuration

- **Strict mode enabled** for maximum type safety
- **Path aliases** configured (`@/*` maps to `./src/*`)
- **ES2020 target** for modern JavaScript features

### Tailwind CSS Configuration

- **Custom color palette** with primary colors (blue theme)
- **Content paths** configured for all component directories
- **JIT mode** enabled for optimal build performance

### Next.js Configuration

- **React Strict Mode** enabled for development warnings
- **Environment variables** configured for API URL
- **App Router** (Next.js 13+) for modern routing

## Troubleshooting

### Port Already in Use

If port 3000 is already in use, you can specify a different port:

```bash
npm run dev -- -p 3001
```

### Module Not Found Errors

If you encounter module not found errors, try:

```bash
rm -rf node_modules package-lock.json
npm install
```

### TypeScript Errors

Ensure your IDE is using the workspace TypeScript version:
- VS Code: `Cmd/Ctrl + Shift + P` → "TypeScript: Select TypeScript Version" → "Use Workspace Version"

## Next Steps

After completing the setup:

1. ✅ Task 1.3 is complete - Next.js with TypeScript and Tailwind CSS is configured
2. Continue with Task 1.4 - Configure environment variables and secrets management
3. Start implementing authentication pages (Phase 12)
4. Build the dashboard and timeline components (Phase 13)

## Verification Checklist

- [ ] Node.js and npm are installed
- [ ] Dependencies are installed (`node_modules` exists)
- [ ] `.env.local` file is created with API URL
- [ ] Development server starts without errors (`npm run dev`)
- [ ] TypeScript compilation works without errors
- [ ] Tailwind CSS classes are applied correctly
- [ ] Hot reload works when editing files
