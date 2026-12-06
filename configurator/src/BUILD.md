# Building the configurator

1. `npm install` (three 0.170.0, fflate 0.8.2, esbuild)
2. `npx esbuild app.js --bundle --minify --format=iife --target=es2020 --outfile=bundle.js`
3. Replace `/*BUNDLE*/` in shell.html with bundle.js (escape `</script` as `<\/script`) and save as greenhouse-tables-configurator.html.
