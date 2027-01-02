/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        bg: "#f5f7f6",
        surface: "#ffffff",
        text: "#172033",
        muted: "#667085",
        border: "#e4e7ec",
        primary: "#0c831f",
        "primary-dark": "#096618",
        "primary-light": "#e8f5e9",
        accent: "#f8cb46",
        "accent-dark": "#d9a91b",
        "accent-light": "#fef8e1",
        success: "#16845b",
        warning: "#b7791f",
        danger: "#c0392b",
      },
      borderRadius: {
        card: "14px",
        control: "10px",
        pill: "9999px",
      },
      spacing: {
        "1": "4px",
        "2": "8px",
        "3": "12px",
        "4": "16px",
        "6": "24px",
        "8": "32px",
      },
    },
  },
  plugins: [],
}