const { defineConfig } = require("@vue/cli-service");

module.exports = defineConfig({
  transpileDependencies: true,
  lintOnSave: false,
  outputDir: "build",
  pages: {
    index: {
      entry: "app/bootstrap.js",
      template: "static/shell.html",
      filename: "index.html",
      title: "Examination Management Portal",
    },
  },
  devServer: {
    port: 8000,
    proxy: {
      "^/api": {
        target: "http://127.0.0.1:5000",
        changeOrigin: true,
      },
    },
  },
});
