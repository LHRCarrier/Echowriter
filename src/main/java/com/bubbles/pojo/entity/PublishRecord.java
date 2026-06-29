package com.bubbles.pojo.entity;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.LocalDateTime;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class PublishRecord {
    private Long id;
    private Long articleId;
    private String platform;
    private String publishStatus;
    private String externalUrl;
    private String externalArticleId;
    private String errorMessage;
    private LocalDateTime publishTime;
    private LocalDateTime createdAt;
}
