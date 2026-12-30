FROM postgres:18-alpine@sha256:8b91ad9fee480dd9c050dd82285299bd6922db2a7cf19afb00fdb936ec561ce5
RUN rm /usr/local/bin/gosu && install -d -o postgres -g postgres /backups
COPY --chmod=755 backup /usr/local/bin/backup
COPY numbers.sql /srv/numbers.sql
USER postgres
ENTRYPOINT []
CMD ["backup"]
