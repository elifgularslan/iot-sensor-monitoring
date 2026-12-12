SELECT message_id, sensor_id, value, unit, qos, sequence, COUNT(*) AS row_count
FROM measurements
GROUP BY message_id, sensor_id, value, unit, qos, sequence
ORDER BY sequence;
