CREATE TABLE activityFeed (
 id STRING, workspace STRING, `action` STRING, rev BIGINT,
 `at` STRING, received AS TO_TIMESTAMP(REPLACE(SUBSTRING(`at`, 1, 19), 'T', ' ')), WATERMARK FOR received AS received - INTERVAL '5' MINUTE
) WITH ('connector'='kafka','topic'='govwiniq','properties.bootstrap.servers'='kafka:9092',
'properties.group.id'='govwiniq-monitor','scan.startup.mode'='earliest-offset','format'='json');
CREATE TABLE counts (workspace STRING, kind STRING, ends TIMESTAMP(3), total BIGINT)
WITH ('connector'='kafka','topic'='govwiniq-hourly','properties.bootstrap.servers'='kafka:9092','format'='json');
INSERT INTO counts SELECT workspace,`action`,window_end,COUNT(DISTINCT id)
FROM TABLE(TUMBLE(TABLE activityFeed,DESCRIPTOR(received),INTERVAL '1' HOUR))
GROUP BY workspace,`action`,window_start,window_end;
