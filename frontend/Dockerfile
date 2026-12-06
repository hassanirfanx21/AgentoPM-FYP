FROM node:18-alpine AS runner

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .

# Next.js bakes rewrites at build time, so the backend address is a build argument.
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=${BACKEND_URL}
RUN npm run build

EXPOSE 3000

CMD ["npm", "run", "start"]
