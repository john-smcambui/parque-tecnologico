# Parque Tecnológico - imagem do frontend (Apache + PHP), com reverse proxy para o backend
FROM php:8.3-apache

RUN a2enmod rewrite proxy proxy_http proxy_wstunnel headers expires \
    && sed -ri -e 's!/var/www/html!/var/www/html/public!g' /etc/apache2/sites-available/*.conf /etc/apache2/apache2.conf

COPY apache-vhost.conf /etc/apache2/conf-available/parque.conf
RUN a2enconf parque

COPY public /var/www/html/public
COPY src /var/www/html/src

RUN chown -R www-data:www-data /var/www/html

EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD curl -fs http://127.0.0.1/healthz || exit 1
