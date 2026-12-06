/** Tailwind (binario standalone): tailwindcss -i app/static/css/input.css -o app/static/css/output.css --minify */
module.exports = {
  content: ["./app/templates/**/*.html", "./app/**/*.py", "./app/static/js/**/*.js"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#eef6ff", 100: "#d9eaff", 500: "#2f6fed", 600: "#1f57c9", 700: "#1b47a3" },
      },
    },
  },
  plugins: [],
};
