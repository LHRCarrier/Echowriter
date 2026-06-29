package com.bubbles.server.mapper;

import com.bubbles.pojo.entity.PublishRecord;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Select;

import java.util.List;

@Mapper
public interface PublishRecordMapper {

    void insert(PublishRecord record);

    void update(PublishRecord record);

    @Select("SELECT * FROM article_publish_record WHERE article_id = #{articleId} ORDER BY created_at DESC")
    List<PublishRecord> findByArticleId(Long articleId);

    @Select("SELECT * FROM article_publish_record WHERE article_id = #{articleId} ORDER BY created_at DESC LIMIT 1")
    PublishRecord findLatestByArticleId(Long articleId);
}
