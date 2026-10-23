/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,jsx}",
  ],
  theme: {
    extend: {
      colors: {
        cyber: {
          bg: '#0a0e1a',
          card: '#0f1628',
          border: '#1a2540',
          accent: '#00d4ff',
          green: '#00ff9d',
          red: '#ff3b5c',
          orange: '#ff8c42',
          yellow: '#ffd60a',
          purple: '#7b61ff',
          muted: '#6b7a99',
          text: '#e2e8f0',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
}
