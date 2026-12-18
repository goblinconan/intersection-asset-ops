/** 智能辅助（P5）：规则引擎建议的生成、查看与处置。 */

import { useState } from "react";
import {
  Alert,
  App as AntApp,
  Button,
  Card,
  Descriptions,
  Input,
  Modal,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import { aiApi, type Recommendation } from "../api/ai";
import { errorMessage } from "../api/client";
import { useQuery } from "../api/useQuery";
import { formatDateTime } from "../utils/format";

const CATEGORIES = [
  { value: "ALERT", label: "告警" },
  { value: "DEVICE", label: "设备" },
  { value: "INVENTORY", label: "库存" },
  { value: "WORK_ORDER", label: "工单" },
];

const SEVERITIES = [
  { value: "CRITICAL", label: "严重" },
  { value: "HIGH", label: "高" },
  { value: "MEDIUM", label: "中" },
  { value: "LOW", label: "低" },
];

const SEVERITY_COLOR: Record<string, string> = {
  CRITICAL: "magenta",
  HIGH: "red",
  MEDIUM: "orange",
  LOW: "blue",
};

const STATUSES = [
  { value: "NEW", label: "待处理" },
  { value: "ACKNOWLEDGED", label: "已确认" },
  { value: "DISMISSED", label: "已忽略" },
  { value: "RESOLVED", label: "已解决" },
];

const STATUS_COLOR: Record<string, string> = {
  NEW: "red",
  ACKNOWLEDGED: "orange",
  DISMISSED: "default",
  RESOLVED: "green",
};

export default function AiInsightsPage() {
  const { message } = AntApp.useApp();
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string | undefined>("NEW");
  const [category, setCategory] = useState<string | undefined>();
  const [severity, setSeverity] = useState<string | undefined>();
  const [detail, setDetail] = useState<Recommendation | null>(null);

  const recommendations = useQuery(
    () =>
      aiApi.list({
        page,
        page_size: 10,
        keyword,
        status,
        category,
        severity,
      }),
    [page, keyword, status, category, severity],
  );
  const summary = useQuery(() => aiApi.summary(), []);

  async function generate() {
    try {
      const result = await aiApi.generate();
      message.success(
        `规则引擎执行完成：新增 ${result.created}，更新 ${result.updated}，自动解决 ${result.resolved}`,
      );
      recommendations.reload();
      summary.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function handle(record: Recommendation, target: "ACKNOWLEDGED" | "DISMISSED") {
    try {
      await aiApi.handle(record.id, target);
      message.success(target === "ACKNOWLEDGED" ? "建议已确认" : "建议已忽略");
      recommendations.reload();
      summary.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  const columns: TableProps<Recommendation>["columns"] = [
    {
      title: "级别",
      dataIndex: "severity",
      width: 80,
      render: (value: string) => (
        <Tag color={SEVERITY_COLOR[value]}>
          {SEVERITIES.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    {
      title: "分类",
      dataIndex: "category",
      width: 80,
      render: (value: string) => CATEGORIES.find((item) => item.value === value)?.label ?? value,
    },
    {
      title: "建议",
      dataIndex: "title",
      render: (value: string, record) => (
        <Button type="link" size="small" style={{ padding: 0 }} onClick={() => setDetail(record)}>
          {value}
        </Button>
      ),
    },
    { title: "说明", dataIndex: "summary", ellipsis: true },
    { title: "规则", dataIndex: "rule_code", width: 160 },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: string) => (
        <Tag color={STATUS_COLOR[value]}>
          {STATUSES.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    {
      title: "生成时间",
      dataIndex: "generated_at",
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "操作",
      width: 140,
      render: (_, record) => (
        <Space size={0}>
          {record.status === "NEW" ? (
            <Button type="link" size="small" onClick={() => handle(record, "ACKNOWLEDGED")}>
              确认
            </Button>
          ) : null}
          {record.status === "NEW" || record.status === "ACKNOWLEDGED" ? (
            <Button type="link" size="small" danger onClick={() => handle(record, "DISMISSED")}>
              忽略
            </Button>
          ) : null}
          <Button type="link" size="small" onClick={() => setDetail(record)}>
            详情
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Alert
        type="info"
        showIcon
        message="辅助建议由规则引擎只读分析现有数据生成，平台不会执行任何设备操作。"
      />

      <Card title="智能辅助总览">
        <Space size="large" wrap>
          <Statistic title="建议总数" value={summary.data?.total ?? 0} />
          <Statistic
            title="待处理"
            value={summary.data?.new ?? 0}
            valueStyle={{ color: "#cf1322" }}
          />
          <Statistic title="告警类" value={summary.data?.by_category.ALERT ?? 0} />
          <Statistic title="设备类" value={summary.data?.by_category.DEVICE ?? 0} />
          <Statistic title="库存类" value={summary.data?.by_category.INVENTORY ?? 0} />
          <Statistic title="工单类" value={summary.data?.by_category.WORK_ORDER ?? 0} />
          <Statistic title="严重" value={summary.data?.by_severity.CRITICAL ?? 0} />
        </Space>
      </Card>

      <Card
        title="辅助建议"
        extra={
          <Button type="primary" onClick={generate}>
            运行规则引擎
          </Button>
        }
      >
        <Space direction="vertical" size="middle" style={{ width: "100%" }}>
          <Space wrap>
            <Input.Search
              allowClear
              placeholder="按标题 / 规则搜索"
              style={{ width: 240 }}
              onSearch={(value) => {
                setPage(1);
                setKeyword(value.trim());
              }}
            />
            <Select
              allowClear
              placeholder="状态"
              style={{ width: 130 }}
              options={STATUSES}
              value={status}
              onChange={(value) => {
                setPage(1);
                setStatus(value);
              }}
            />
            <Select
              allowClear
              placeholder="分类"
              style={{ width: 120 }}
              options={CATEGORIES}
              value={category}
              onChange={(value) => {
                setPage(1);
                setCategory(value);
              }}
            />
            <Select
              allowClear
              placeholder="级别"
              style={{ width: 120 }}
              options={SEVERITIES}
              value={severity}
              onChange={(value) => {
                setPage(1);
                setSeverity(value);
              }}
            />
          </Space>
          <Table
            rowKey="id"
            size="small"
            loading={recommendations.loading}
            columns={columns}
            dataSource={recommendations.data?.items ?? []}
            pagination={{
              current: page,
              pageSize: 10,
              total: recommendations.data?.total ?? 0,
              onChange: setPage,
            }}
          />
        </Space>
      </Card>

      <Modal
        title="建议详情"
        open={detail !== null}
        onCancel={() => setDetail(null)}
        footer={null}
        destroyOnHidden
        width={720}
      >
        {detail ? (
          <Space direction="vertical" size="middle" style={{ width: "100%" }}>
            <Descriptions
              column={2}
              size="small"
              items={[
                { key: "title", label: "建议", children: detail.title, span: 2 },
                {
                  key: "severity",
                  label: "级别",
                  children:
                    SEVERITIES.find((item) => item.value === detail.severity)?.label ??
                    detail.severity,
                },
                {
                  key: "category",
                  label: "分类",
                  children:
                    CATEGORIES.find((item) => item.value === detail.category)?.label ??
                    detail.category,
                },
                { key: "rule", label: "规则编码", children: detail.rule_code },
                {
                  key: "status",
                  label: "状态",
                  children: STATUSES.find((item) => item.value === detail.status)?.label,
                },
                {
                  key: "generated",
                  label: "生成时间",
                  children: formatDateTime(detail.generated_at),
                },
                { key: "handled_by", label: "处置人", children: detail.handled_by ?? "—" },
              ]}
            />
            <div>
              <strong>说明</strong>
              <p>{detail.summary}</p>
            </div>
            <div>
              <strong>证据</strong>
              <pre style={{ whiteSpace: "pre-wrap", margin: 0 }}>
                {JSON.stringify(detail.evidence ?? {}, null, 2)}
              </pre>
            </div>
          </Space>
        ) : null}
      </Modal>
    </Space>
  );
}
