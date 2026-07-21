# Dev-oriented image: runs the Vite dev server with hot reload.
# For a production build you'd instead `npm run build` and serve dist/ via nginx.
FROM node:20-slim

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm install

COPY . .

EXPOSE 5173

# --host makes the dev server reachable from outside the container.
CMD ["npm", "run", "dev", "--", "--host"]
