package com.bubbles.pojo.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.LocalDateTime;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
@Schema(description = "外部平台发布记录")
public class PublishRecordVO {

    @Schema(description = "记录ID")
    private Long id;

    @Schema(description = "关联稿件ID")
    private Long articleId;

    @Schema(description = "目标平台")
    private String platform;

    @Schema(description = "发布状态: pending/publishing/success/failed")
    private String publishStatus;

    @Schema(description = "外部平台文章链接")
    private String externalUrl;

    @Schema(description = "外部平台文章ID")
    private String externalArticleId;

    @Schema(description = "失败原因")
    private String errorMessage;

    @Schema(description = "发布时间")
    private LocalDateTime publishTime;

    @Schema(description = "记录创建时间")
    private LocalDateTime createdAt;
}
