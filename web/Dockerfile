FROM nginx:1.28-alpine
COPY index.html app.js style.css /usr/share/nginx/html/
COPY default.conf.template /etc/nginx/templates/
COPY 19-helpdesk-resolver.envsh /docker-entrypoint.d/
RUN chmod +x /docker-entrypoint.d/19-helpdesk-resolver.envsh
