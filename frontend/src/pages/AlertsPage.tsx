/** 实时告警（P3）：告警上报、确认、解决与转工单。 */

import { useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import { assetMasterApi } from "../api/assetMaster";
import { errorMessage } from "../api/client";
import { alertApi, monitoringApi, type Alert } from "../api/monitoring";
import { useQuery } from "../api/useQuery";
import { formatDateTime } from "../utils/format";

const SEVERITIES = [
  { value: "CRITICAL", label: "严重" },
  { value: "HIGH", label: "高" },
  { value: "MEDIUM", label: "中" },
  { value: "LOW", label: "低" },
  { value: "INFO", label: "提示" },
];

const SEVERITY_COLOR: Record<string, string> = {
  CRITICAL: "magenta",
  HIGH: "red",
  MEDIUM: "orange",
  LOW: "blue",
  INFO: "default",
};

const STATUS_OPTIONS = [
  { value: "OPEN", label: "待确认" },
  { value: "ACKNOWLEDGED", label: "已确认" },
  { value: "RESOLVED", label: "已解决" },
  { value: "CLOSED", label: "已关闭" },
];

const STATUS_COLOR: Record<string, string> = {
  OPEN: "red",
  ACKNOWLEDGED: "orange",
  RESOLVED: "green",
  CLOSED: "default",
};

const WORK_ORDER_TYPES = [
  { value: "FAULT", label: "故障处理" },
  { value: "MAINTENANCE", label: "维护保养" },
  { value: "SERVICE_REQUEST", label: "服务请求" },
  { value: "INSPECTION", label: "巡检" },
];

export default function AlertsPage() {
  const { message } = AntApp.useApp();
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string | undefined>();
  const [severity, setSeverity] = useState<string | undefined>();
  const [reportOpen, setReportOpen] = useState(false);
  const [convertTarget, setConvertTarget] = useState<Alert | null>(null);
  const [reportForm] = Form.useForm();
  const [convertForm] = Form.useForm();

  const alerts = useQuery(
    () => alertApi.list({ page, page_size: 10, keyword, status, severity }),
    [page, keyword, status, severity],
  );
  const summary = useQuery(() => alertApi.summary(), []);
  const sources = useQuery(() => monitoringApi.sourceOptions(), []);
  const assets = useQuery(() => assetMasterApi.assetOptions(), []);

  const sourceOptions = (sources.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.code ?? ""} ${item.name ?? ""}`,
  }));
  const assetOptions = (assets.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.asset_no ?? ""} ${item.name ?? ""}`,
  }));

  async function submitReport() {
    try {
      const values = await reportForm.validateFields();
      const result = await alertApi.report(values);
      message.success(result.created ? "告警已上报" : "告警已更新");
      setReportOpen(false);
      reportForm.resetFields();
      alerts.reload();
      summary.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function acknowledge(record: Alert) {
    try {
      await alertApi.acknowledge(record.id);
      message.success("告警已确认");
      alerts.reload();
      summary.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function resolve(record: Alert) {
    try {
      await alertApi.resolve(record.id, { note: "页面标记解决" });
      message.success("告警已解决");
      alerts.reload();
      summary.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function submitConvert() {
    if (!convertTarget) return;
    try {
      const values = await convertForm.validateFields();
      await alertApi.toWorkOrder(convertTarget.id, values);
      message.success("已转为工单");
      setConvertTarget(null);
      convertForm.resetFields();
      alerts.reload();
      summary.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  const columns: TableProps<Alert>["columns"] = [
    {
      title: "告警标题",
      dataIndex: "title",
      ellipsis: true,
      render: (value: string, record) => (
        <span>
          {value}
          {record.description ? <div className="cell-sub">{record.description}</div> : null}
        </span>
      ),
    },
    {
      title: "资产",
      width: 190,
      render: (_, record) =>
        record.asset_id ? `${record.asset_no ?? ""} ${record.asset_name ?? ""}` : "—",
    },
    { title: "监控源", dataIndex: "source_name", width: 140 },
    {
      title: "级别",
      dataIndex: "severity",
      width: 90,
      render: (value: string) => (
        <Tag color={SEVERITY_COLOR[value]}>
          {SEVERITIES.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <Tag color={STATUS_COLOR[value]}>
          {STATUS_OPTIONS.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    {
      title: "发生时间",
      dataIndex: "occurred_at",
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "工单",
      dataIndex: "work_order_code",
      width: 190,
      render: (value: string | null) => (value ? <Tag color="blue">{value}</Tag> : "—"),
    },
    {
      title: "操作",
      width: 210,
      render: (_, record) => (
        <Space size={0}>
          {record.status === "OPEN" ? (
            <Button type="link" size="small" onClick={() => acknowledge(record)}>
              确认
            </Button>
          ) : null}
          {record.status === "OPEN" || record.status === "ACKNOWLEDGED" ? (
            <Button type="link" size="small" onClick={() => resolve(record)}>
              解决
            </Button>
          ) : null}
          {(record.status === "OPEN" || record.status === "ACKNOWLEDGED") &&
          !record.work_order_id ? (
            <Button
              type="link"
              size="small"
              onClick={() => {
                convertForm.resetFields();
                convertForm.setFieldsValue({
                  work_order_type: "FAULT",
                  priority: record.severity === "CRITICAL" ? "URGENT" : "HIGH",
                });
                setConvertTarget(record);
              }}
            >
              转工单
            </Button>
          ) : null}
        </Space>
      ),
    },
  ];

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card title="告警总览">
        <Space size="large" wrap>
          <Statistic title="告警总数" value={summary.data?.total ?? 0} />
          <Statistic title="未处理" value={summary.data?.unresolved ?? 0} valueStyle={{ color: "#cf1322" }} />
          <Statistic title="严重" value={summary.data?.by_severity.CRITICAL ?? 0} />
          <Statistic title="高" value={summary.data?.by_severity.HIGH ?? 0} />
          <Statistic title="已解决" value={summary.data?.by_status.RESOLVED ?? 0} />
        </Space>
      </Card>

      <Card
        title="实时告警"
        extra={
          <Button
            type="primary"
            onClick={() => {
              reportForm.resetFields();
              reportForm.setFieldsValue({ severity: "MEDIUM" });
              setReportOpen(true);
            }}
          >
            上报告警
          </Button>
        }
      >
        <Space direction="vertical" size="middle" style={{ width: "100%" }}>
          <Space wrap>
            <Input.Search
              allowClear
              placeholder="按标题 / 外部告警号搜索"
              style={{ width: 240 }}
              onSearch={(value) => {
                setPage(1);
                setKeyword(value.trim());
              }}
            />
            <Select
              allowClear
              placeholder="状态"
              style={{ width: 140 }}
              options={STATUS_OPTIONS}
              value={status}
              onChange={(value) => {
                setPage(1);
                setStatus(value);
              }}
            />
            <Select
              allowClear
              placeholder="严重级别"
              style={{ width: 140 }}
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
            loading={alerts.loading}
            columns={columns}
            dataSource={alerts.data?.items ?? []}
            pagination={{
              current: page,
              pageSize: 10,
              total: alerts.data?.total ?? 0,
              onChange: setPage,
            }}
          />
        </Space>
      </Card>

      <Modal
        title="上报告警"
        open={reportOpen}
        onCancel={() => setReportOpen(false)}
        onOk={submitReport}
        destroyOnHidden
      >
        <Form form={reportForm} layout="vertical">
          <Form.Item
            name="source_id"
            label="监控源"
            rules={[{ required: true, message: "请选择监控源" }]}
          >
            <Select showSearch optionFilterProp="label" options={sourceOptions} />
          </Form.Item>
          <Form.Item
            name="external_id"
            label="外部告警号"
            rules={[{ required: true, message: "请输入外部告警号" }]}
          >
            <Input placeholder="监控系统告警 ID" maxLength={200} />
          </Form.Item>
          <Form.Item name="asset_id" label="关联资产">
            <Select allowClear showSearch optionFilterProp="label" options={assetOptions} />
          </Form.Item>
          <Form.Item
            name="title"
            label="告警标题"
            rules={[{ required: true, message: "请输入告警标题" }]}
          >
            <Input maxLength={300} />
          </Form.Item>
          <Form.Item name="severity" label="严重级别" rules={[{ required: true }]}>
            <Select options={SEVERITIES} />
          </Form.Item>
          <Form.Item name="description" label="告警详情">
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={convertTarget ? `转工单：${convertTarget.title}` : "转工单"}
        open={convertTarget !== null}
        onCancel={() => setConvertTarget(null)}
        onOk={submitConvert}
        destroyOnHidden
      >
        <Form form={convertForm} layout="vertical">
          <Form.Item name="work_order_type" label="工单类型" rules={[{ required: true }]}>
            <Select options={WORK_ORDER_TYPES} />
          </Form.Item>
          <Form.Item name="priority" label="优先级" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "LOW", label: "低" },
                { value: "MEDIUM", label: "中" },
                { value: "HIGH", label: "高" },
                { value: "URGENT", label: "紧急" },
              ]}
            />
          </Form.Item>
          <Form.Item name="assignee" label="处理人">
            <Input maxLength={100} />
          </Form.Item>
          <Form.Item name="description" label="处理说明">
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
