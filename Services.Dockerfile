FROM eclipse-mosquitto:2@sha256:fa12172a051310efe5bcb7a6a11b77bd5faacb82cbacd7742aa758bf024fd8e4 AS broker
USER root
RUN apk upgrade --no-cache
USER 1883:1883

FROM grafana/grafana:13.4.0@sha256:0dcf4655bb133fe9f477dadc16c89b28d3da234b4598221ea693c391ac0d68b2 AS grafana
USER root
RUN apk upgrade --no-cache
USER 472
