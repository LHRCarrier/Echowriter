-- B站专栏发布记录表
-- 用于追踪稿件在外部平台的发布状态
CREATE TABLE IF NOT EXISTS article_publish_record (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    article_id BIGINT NOT NULL COMMENT '关联的稿件ID',
    platform VARCHAR(20) NOT NULL DEFAULT 'bilibili' COMMENT '目标平台',
    publish_status VARCHAR(20) NOT NULL DEFAULT 'pending' COMMENT '发布状态: pending/publishing/success/failed',
    external_url VARCHAR(500) DEFAULT '' COMMENT '外部平台文章链接',
    external_article_id VARCHAR(100) DEFAULT '' COMMENT '外部平台文章ID(cv号/aid/opus)',
    error_message VARCHAR(1000) DEFAULT '' COMMENT '失败原因',
    publish_time DATETIME COMMENT '发布时间',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '记录创建时间',
    INDEX idx_article_id (article_id),
    INDEX idx_platform_status (platform, publish_status)
) COMMENT='外部平台发布记录表';
