FROM postgres:18-trixie@sha256:6ffe8a1f493d046f17c6ba72238347d9b9c63bf90d1dd385ecee394942eaf8bc
RUN rm /usr/local/bin/gosu && install -d -o postgres -g postgres /backups
COPY --chmod=755 backup /usr/local/bin/backup
COPY numbers.sql /srv/numbers.sql
USER postgres
ENTRYPOINT []
CMD ["backup"]
