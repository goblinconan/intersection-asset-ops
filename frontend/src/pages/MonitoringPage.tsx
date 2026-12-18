/** 设备状态（P3）：监控源、资产映射与状态快照。 */

import { useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import { assetMasterApi } from "../api/assetMaster";
import { errorMessage } from "../api/client";
import {
  monitoringApi,
  type AssetMapping,
  type MonitorSource,
  type StatusSnapshot,
} from "../api/monitoring";
import { useQuery } from "../api/useQuery";
import { formatDateTime } from "../utils/format";

const SOURCE_TYPES = [
  { value: "ZABBIX", label: "Zabbix" },
  { value: "LIBRENMS", label: "LibreNMS" },
  { value: "SNMP", label: "SNMP" },
  { value: "MANUAL", label: "人工上报" },
];

const SNAPSHOT_STATES = [
  { value: "ONLINE", label: "在线" },
  { value: "OFFLINE", label: "离线" },
  { value: "UNKNOWN", label: "未知" },
];

const STATE_COLOR: Record<string, string> = {
  ONLINE: "green",
  OFFLINE: "red",
  UNKNOWN: "orange",
};

export default function MonitoringPage() {
  const { message } = AntApp.useApp();
  const [tab, setTab] = useState("sources");
  const [sourcePage, setSourcePage] = useState(1);
  const [mappingPage, setMappingPage] = useState(1);
  const [snapshotPage, setSnapshotPage] = useState(1);
  const [snapshotState, setSnapshotState] = useState<string | undefined>();
  const [sourceOpen, setSourceOpen] = useState(false);
  const [mappingOpen, setMappingOpen] = useState(false);
  const [snapshotOpen, setSnapshotOpen] = useState(false);
  const [sourceForm] = Form.useForm();
  const [mappingForm] = Form.useForm();
  const [snapshotForm] = Form.useForm();

  const summary = useQuery(() => monitoringApi.summary(), []);
  const sources = useQuery(
    () => monitoringApi.sources({ page: sourcePage, page_size: 10 }),
    [sourcePage],
  );
  const mappings = useQuery(
    () => monitoringApi.mappings({ page: mappingPage, page_size: 10 }),
    [mappingPage],
  );
  const snapshots = useQuery(
    () =>
      monitoringApi.snapshots({
        page: snapshotPage,
        page_size: 10,
        state: snapshotState,
      }),
    [snapshotPage, snapshotState],
  );
  const sourceOptionsData = useQuery(() => monitoringApi.sourceOptions(), []);
  const assets = useQuery(() => assetMasterApi.assetOptions(), []);

  const sourceOptions = (sourceOptionsData.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.code ?? ""} ${item.name ?? ""}`,
  }));
  const assetOptions = (assets.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.asset_no ?? ""} ${item.name ?? ""}`,
  }));

  async function submitSource() {
    try {
      const values = await sourceForm.validateFields();
      await monitoringApi.createSource(values);
      message.success("监控源已创建");
      setSourceOpen(false);
      sourceForm.resetFields();
      sources.reload();
      summary.reload();
      sourceOptionsData.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitMapping() {
    try {
      const values = await mappingForm.validateFields();
      await monitoringApi.createMapping(values);
      message.success("资产映射已创建");
      setMappingOpen(false);
      mappingForm.resetFields();
      mappings.reload();
      summary.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitSnapshot() {
    try {
      const values = await snapshotForm.validateFields();
      await monitoringApi.reportSnapshot(values);
      message.success("状态快照已上报");
      setSnapshotOpen(false);
      snapshotForm.resetFields();
      snapshots.reload();
      summary.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function toggleSource(record: MonitorSource) {
    try {
      await monitoringApi.updateSource(record.id, {
        status: record.status === "ACTIVE" ? "DISABLED" : "ACTIVE",
      });
      sources.reload();
      summary.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function toggleMapping(record: AssetMapping) {
    try {
      await monitoringApi.updateMapping(record.id, {
        status: record.status === "ACTIVE" ? "DISABLED" : "ACTIVE",
      });
      mappings.reload();
      summary.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  const sourceColumns: TableProps<MonitorSource>["columns"] = [
    { title: "编码", dataIndex: "code", width: 150 },
    { title: "名称", dataIndex: "name" },
    {
      title: "类型",
      dataIndex: "source_type",
      width: 120,
      render: (value: string) => SOURCE_TYPES.find((item) => item.value === value)?.label ?? value,
    },
    { title: "接入地址", dataIndex: "endpoint", ellipsis: true },
    { title: "映射数", dataIndex: "mapping_count", width: 90 },
    { title: "告警数", dataIndex: "alert_count", width: 90 },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: string) => (
        <Tag color={value === "ACTIVE" ? "green" : "default"}>
          {value === "ACTIVE" ? "启用" : "停用"}
        </Tag>
      ),
    },
    {
      title: "操作",
      width: 90,
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => toggleSource(record)}>
          {record.status === "ACTIVE" ? "停用" : "启用"}
        </Button>
      ),
    },
  ];

  const mappingColumns: TableProps<AssetMapping>["columns"] = [
    {
      title: "资产",
      render: (_, record) => (
        <span>
          {record.asset_no ?? "—"} {record.asset_name ?? ""}
        </span>
      ),
    },
    {
      title: "监控源",
      render: (_, record) => `${record.source_code ?? ""} ${record.source_name ?? ""}`,
    },
    { title: "外部对象", dataIndex: "external_id", width: 180 },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: string) => (
        <Tag color={value === "ACTIVE" ? "green" : "default"}>
          {value === "ACTIVE" ? "启用" : "停用"}
        </Tag>
      ),
    },
    { title: "说明", dataIndex: "description", ellipsis: true },
    {
      title: "操作",
      width: 90,
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => toggleMapping(record)}>
          {record.status === "ACTIVE" ? "停用" : "启用"}
        </Button>
      ),
    },
  ];

  const snapshotColumns: TableProps<StatusSnapshot>["columns"] = [
    {
      title: "资产",
      render: (_, record) => (
        <span>
          {record.asset_no ?? "—"} {record.asset_name ?? ""}
        </span>
      ),
    },
    { title: "监控源", dataIndex: "source_name", width: 160 },
    {
      title: "状态",
      dataIndex: "state",
      width: 90,
      render: (value: string) => (
        <Tag color={STATE_COLOR[value]}>
          {SNAPSHOT_STATES.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    {
      title: "采集时间",
      dataIndex: "checked_at",
      width: 180,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "延迟(ms)",
      dataIndex: "latency_ms",
      width: 100,
      render: (value: number | null) => value ?? "—",
    },
    { title: "说明", dataIndex: "message", ellipsis: true },
  ];

  const devices = summary.data?.devices;

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card title="设备状态总览">
        <Space size="large" wrap>
          <Statistic title="监控源" value={summary.data?.active_sources ?? 0} suffix="启用" />
          <Statistic title="资产映射" value={summary.data?.mappings ?? 0} />
          <Statistic title="在线设备" value={devices?.ONLINE ?? 0} valueStyle={{ color: "#389e0d" }} />
          <Statistic title="离线设备" value={devices?.OFFLINE ?? 0} valueStyle={{ color: "#cf1322" }} />
          <Statistic title="状态未知" value={devices?.UNKNOWN ?? 0} />
          <Statistic title="未采集" value={devices?.NO_DATA ?? 0} />
          <Statistic title="未处理告警" value={summary.data?.open_alerts ?? 0} valueStyle={{ color: "#d46b08" }} />
        </Space>
      </Card>

      <Card>
        <Tabs
          activeKey={tab}
          onChange={setTab}
          items={[
            {
              key: "sources",
              label: "监控源",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Space style={{ justifyContent: "flex-end", width: "100%" }}>
                    <Button
                      type="primary"
                      onClick={() => {
                        sourceForm.resetFields();
                        sourceForm.setFieldsValue({ source_type: "MANUAL", status: "ACTIVE" });
                        setSourceOpen(true);
                      }}
                    >
                      新建监控源
                    </Button>
                  </Space>
                  <Table
                    rowKey="id"
                    size="small"
                    loading={sources.loading}
                    columns={sourceColumns}
                    dataSource={sources.data?.items ?? []}
                    pagination={{
                      current: sourcePage,
                      pageSize: 10,
                      total: sources.data?.total ?? 0,
                      onChange: setSourcePage,
                    }}
                  />
                </Space>
              ),
            },
            {
              key: "mappings",
              label: "资产映射",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Space style={{ justifyContent: "flex-end", width: "100%" }}>
                    <Button
                      type="primary"
                      onClick={() => {
                        mappingForm.resetFields();
                        mappingForm.setFieldsValue({ status: "ACTIVE" });
                        setMappingOpen(true);
                      }}
                    >
                      新建映射
                    </Button>
                  </Space>
                  <Table
                    rowKey="id"
                    size="small"
                    loading={mappings.loading}
                    columns={mappingColumns}
                    dataSource={mappings.data?.items ?? []}
                    pagination={{
                      current: mappingPage,
                      pageSize: 10,
                      total: mappings.data?.total ?? 0,
                      onChange: setMappingPage,
                    }}
                  />
                </Space>
              ),
            },
            {
              key: "snapshots",
              label: "状态快照",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Space style={{ justifyContent: "space-between", width: "100%" }}>
                    <Select
                      allowClear
                      placeholder="按状态筛选"
                      style={{ width: 160 }}
                      options={SNAPSHOT_STATES}
                      value={snapshotState}
                      onChange={(value) => {
                        setSnapshotPage(1);
                        setSnapshotState(value);
                      }}
                    />
                    <Button
                      type="primary"
                      onClick={() => {
                        snapshotForm.resetFields();
                        snapshotForm.setFieldsValue({ state: "ONLINE" });
                        setSnapshotOpen(true);
                      }}
                    >
                      上报状态
                    </Button>
                  </Space>
                  <Table
                    rowKey="id"
                    size="small"
                    loading={snapshots.loading}
                    columns={snapshotColumns}
                    dataSource={snapshots.data?.items ?? []}
                    pagination={{
                      current: snapshotPage,
                      pageSize: 10,
                      total: snapshots.data?.total ?? 0,
                      onChange: setSnapshotPage,
                    }}
                  />
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title="新建监控源"
        open={sourceOpen}
        onCancel={() => setSourceOpen(false)}
        onOk={submitSource}
        destroyOnHidden
      >
        <Form form={sourceForm} layout="vertical">
          <Form.Item name="code" label="编码" rules={[{ required: true, message: "请输入编码" }]}>
            <Input placeholder="例如 ZABBIX-MAIN" maxLength={50} />
          </Form.Item>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input maxLength={200} />
          </Form.Item>
          <Form.Item
            name="source_type"
            label="监控类型"
            rules={[{ required: true, message: "请选择监控类型" }]}
          >
            <Select options={SOURCE_TYPES} />
          </Form.Item>
          <Form.Item name="endpoint" label="接入地址">
            <Input placeholder="https://zabbix.example/api" maxLength={500} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="新建资产映射"
        open={mappingOpen}
        onCancel={() => setMappingOpen(false)}
        onOk={submitMapping}
        destroyOnHidden
      >
        <Form form={mappingForm} layout="vertical">
          <Form.Item name="asset_id" label="资产" rules={[{ required: true, message: "请选择资产" }]}>
            <Select showSearch optionFilterProp="label" options={assetOptions} />
          </Form.Item>
          <Form.Item
            name="source_id"
            label="监控源"
            rules={[{ required: true, message: "请选择监控源" }]}
          >
            <Select showSearch optionFilterProp="label" options={sourceOptions} />
          </Form.Item>
          <Form.Item
            name="external_id"
            label="外部对象标识"
            rules={[{ required: true, message: "请输入外部对象标识" }]}
          >
            <Input placeholder="主机 ID / 设备序列号" maxLength={200} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="上报设备状态"
        open={snapshotOpen}
        onCancel={() => setSnapshotOpen(false)}
        onOk={submitSnapshot}
        destroyOnHidden
      >
        <Form form={snapshotForm} layout="vertical">
          <Form.Item name="asset_id" label="资产" rules={[{ required: true, message: "请选择资产" }]}>
            <Select showSearch optionFilterProp="label" options={assetOptions} />
          </Form.Item>
          <Form.Item
            name="source_id"
            label="监控源"
            rules={[{ required: true, message: "请选择监控源" }]}
          >
            <Select showSearch optionFilterProp="label" options={sourceOptions} />
          </Form.Item>
          <Form.Item name="state" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select options={SNAPSHOT_STATES} />
          </Form.Item>
          <Form.Item name="latency_ms" label="探测延迟(ms)">
            <InputNumber min={0} max={600000} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="message" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
