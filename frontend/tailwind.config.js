/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      boxShadow: {
        'brutal': '6px 6px 0px 0px rgba(15,23,42,1)',
        'brutal-sm': '3px 3px 0px 0px rgba(15,23,42,1)',
      }
    },
  },
  plugins: [],
}
