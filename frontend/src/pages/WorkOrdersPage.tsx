/** 工单（P3）：故障、维护、服务请求与巡检的统一处理流程。 */

import { useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Descriptions,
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
import { itsmApi, type WorkOrder } from "../api/itsm";
import { useQuery } from "../api/useQuery";
import { formatDateTime } from "../utils/format";

const TYPES = [
  { value: "FAULT", label: "故障处理" },
  { value: "MAINTENANCE", label: "维护保养" },
  { value: "SERVICE_REQUEST", label: "服务请求" },
  { value: "INSPECTION", label: "巡检" },
];

const PRIORITIES = [
  { value: "LOW", label: "低" },
  { value: "MEDIUM", label: "中" },
  { value: "HIGH", label: "高" },
  { value: "URGENT", label: "紧急" },
];

const PRIORITY_COLOR: Record<string, string> = {
  LOW: "default",
  MEDIUM: "blue",
  HIGH: "orange",
  URGENT: "magenta",
};

const STATUSES = [
  { value: "OPEN", label: "待指派" },
  { value: "ASSIGNED", label: "已指派" },
  { value: "IN_PROGRESS", label: "处理中" },
  { value: "PENDING_VERIFY", label: "待验收" },
  { value: "CLOSED", label: "已关闭" },
  { value: "CANCELLED", label: "已取消" },
];

const STATUS_COLOR: Record<string, string> = {
  OPEN: "red",
  ASSIGNED: "orange",
  IN_PROGRESS: "blue",
  PENDING_VERIFY: "gold",
  CLOSED: "green",
  CANCELLED: "default",
};

export default function WorkOrdersPage() {
  const { message, modal } = AntApp.useApp();
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string | undefined>();
  const [priority, setPriority] = useState<string | undefined>();
  const [type, setType] = useState<string | undefined>();
  const [createOpen, setCreateOpen] = useState(false);
  const [assignTarget, setAssignTarget] = useState<WorkOrder | null>(null);
  const [closeTarget, setCloseTarget] = useState<WorkOrder | null>(null);
  const [detail, setDetail] = useState<WorkOrder | null>(null);
  const [createForm] = Form.useForm();
  const [assignForm] = Form.useForm();
  const [closeForm] = Form.useForm();

  const orders = useQuery(
    () =>
      itsmApi.list({
        page,
        page_size: 10,
        keyword,
        status,
        priority,
        work_order_type: type,
      }),
    [page, keyword, status, priority, type],
  );
  const summary = useQuery(() => itsmApi.summary(), []);
  const assets = useQuery(() => assetMasterApi.assetOptions(), []);

  const assetOptions = (assets.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.asset_no ?? ""} ${item.name ?? ""}`,
  }));

  function refresh() {
    orders.reload();
    summary.reload();
  }

  async function submitCreate() {
    try {
      const values = await createForm.validateFields();
      await itsmApi.create(values);
      message.success("工单已创建");
      setCreateOpen(false);
      createForm.resetFields();
      refresh();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitAssign() {
    if (!assignTarget) return;
    try {
      const values = await assignForm.validateFields();
      await itsmApi.transition(assignTarget.id, { status: "ASSIGNED", ...values });
      message.success("工单已指派");
      setAssignTarget(null);
      assignForm.resetFields();
      refresh();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitClose() {
    if (!closeTarget) return;
    try {
      const values = await closeForm.validateFields();
      await itsmApi.transition(closeTarget.id, { status: "CLOSED", ...values });
      message.success("工单已关闭");
      setCloseTarget(null);
      closeForm.resetFields();
      refresh();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function move(record: WorkOrder, target: string) {
    try {
      await itsmApi.transition(record.id, { status: target });
      message.success("工单状态已更新");
      refresh();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  function cancel(record: WorkOrder) {
    modal.confirm({
      title: "取消工单",
      content: `确认取消工单 ${record.code}？取消后不可恢复。`,
      okText: "取消工单",
      cancelText: "返回",
      onOk: () => move(record, "CANCELLED"),
    });
  }

  async function openDetail(record: WorkOrder) {
    try {
      setDetail(await itsmApi.detail(record.id));
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  const columns: TableProps<WorkOrder>["columns"] = [
    { title: "工单号", dataIndex: "code", width: 180 },
    {
      title: "标题",
      dataIndex: "title",
      ellipsis: true,
      render: (value: string, record) => (
        <Button type="link" size="small" style={{ padding: 0 }} onClick={() => openDetail(record)}>
          {value}
        </Button>
      ),
    },
    {
      title: "类型",
      dataIndex: "work_order_type",
      width: 110,
      render: (value: string) => TYPES.find((item) => item.value === value)?.label ?? value,
    },
    {
      title: "资产",
      width: 190,
      render: (_, record) =>
        record.asset_id ? `${record.asset_no ?? ""} ${record.asset_name ?? ""}` : "—",
    },
    {
      title: "优先级",
      dataIndex: "priority",
      width: 90,
      render: (value: string) => (
        <Tag color={PRIORITY_COLOR[value]}>
          {PRIORITIES.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <Tag color={STATUS_COLOR[value]}>
          {STATUSES.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    { title: "处理人", dataIndex: "assignee", width: 110 },
    {
      title: "截止时间",
      dataIndex: "due_at",
      width: 170,
      render: (value: string | null) => formatDateTime(value),
    },
    {
      title: "操作",
      width: 220,
      render: (_, record) => (
        <Space size={0}>
          {record.status === "OPEN" ? (
            <Button
              type="link"
              size="small"
              onClick={() => {
                assignForm.resetFields();
                setAssignTarget(record);
              }}
            >
              指派
            </Button>
          ) : null}
          {record.status === "ASSIGNED" ? (
            <Button type="link" size="small" onClick={() => move(record, "IN_PROGRESS")}>
              开始处理
            </Button>
          ) : null}
          {record.status === "IN_PROGRESS" ? (
            <Button type="link" size="small" onClick={() => move(record, "PENDING_VERIFY")}>
              提交验收
            </Button>
          ) : null}
          {record.status === "PENDING_VERIFY" ? (
            <Button
              type="link"
              size="small"
              onClick={() => {
                closeForm.resetFields();
                setCloseTarget(record);
              }}
            >
              关闭
            </Button>
          ) : null}
          {record.status === "OPEN" || record.status === "ASSIGNED" ? (
            <Button type="link" size="small" danger onClick={() => cancel(record)}>
              取消
            </Button>
          ) : null}
          <Button type="link" size="small" onClick={() => openDetail(record)}>
            详情
          </Button>
        </Space>
      ),
    },
  ];

  const byStatus = summary.data?.by_status ?? {};

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card title="工单总览">
        <Space size="large" wrap>
          <Statistic title="工单总数" value={summary.data?.total ?? 0} />
          <Statistic title="待指派" value={byStatus.OPEN ?? 0} valueStyle={{ color: "#cf1322" }} />
          <Statistic title="处理中" value={(byStatus.ASSIGNED ?? 0) + (byStatus.IN_PROGRESS ?? 0)} />
          <Statistic title="待验收" value={byStatus.PENDING_VERIFY ?? 0} />
          <Statistic title="已关闭" value={byStatus.CLOSED ?? 0} valueStyle={{ color: "#389e0d" }} />
          <Statistic title="已逾期" value={summary.data?.overdue ?? 0} />
        </Space>
      </Card>

      <Card
        title="工单列表"
        extra={
          <Button
            type="primary"
            onClick={() => {
              createForm.resetFields();
              createForm.setFieldsValue({ work_order_type: "FAULT", priority: "MEDIUM" });
              setCreateOpen(true);
            }}
          >
            新建工单
          </Button>
        }
      >
        <Space direction="vertical" size="middle" style={{ width: "100%" }}>
          <Space wrap>
            <Input.Search
              allowClear
              placeholder="按工单号 / 标题 / 处理人搜索"
              style={{ width: 260 }}
              onSearch={(value) => {
                setPage(1);
                setKeyword(value.trim());
              }}
            />
            <Select
              allowClear
              placeholder="状态"
              style={{ width: 140 }}
              options={STATUSES}
              value={status}
              onChange={(value) => {
                setPage(1);
                setStatus(value);
              }}
            />
            <Select
              allowClear
              placeholder="优先级"
              style={{ width: 130 }}
              options={PRIORITIES}
              value={priority}
              onChange={(value) => {
                setPage(1);
                setPriority(value);
              }}
            />
            <Select
              allowClear
              placeholder="类型"
              style={{ width: 140 }}
              options={TYPES}
              value={type}
              onChange={(value) => {
                setPage(1);
                setType(value);
              }}
            />
          </Space>
          <Table
            rowKey="id"
            size="small"
            loading={orders.loading}
            columns={columns}
            dataSource={orders.data?.items ?? []}
            pagination={{
              current: page,
              pageSize: 10,
              total: orders.data?.total ?? 0,
              onChange: setPage,
            }}
          />
        </Space>
      </Card>

      <Modal
        title="新建工单"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={submitCreate}
        destroyOnHidden
      >
        <Form form={createForm} layout="vertical">
          <Form.Item name="title" label="标题" rules={[{ required: true, message: "请输入标题" }]}>
            <Input maxLength={300} />
          </Form.Item>
          <Form.Item
            name="work_order_type"
            label="工单类型"
            rules={[{ required: true, message: "请选择类型" }]}
          >
            <Select options={TYPES} />
          </Form.Item>
          <Form.Item name="priority" label="优先级" rules={[{ required: true }]}>
            <Select options={PRIORITIES} />
          </Form.Item>
          <Form.Item name="asset_id" label="关联资产">
            <Select allowClear showSearch optionFilterProp="label" options={assetOptions} />
          </Form.Item>
          <Form.Item name="assignee" label="处理人">
            <Input maxLength={100} />
          </Form.Item>
          <Form.Item name="description" label="工单说明">
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={assignTarget ? `指派工单：${assignTarget.code}` : "指派工单"}
        open={assignTarget !== null}
        onCancel={() => setAssignTarget(null)}
        onOk={submitAssign}
        destroyOnHidden
      >
        <Form form={assignForm} layout="vertical">
          <Form.Item
            name="assignee"
            label="处理人"
            rules={[{ required: true, message: "请输入处理人" }]}
          >
            <Input maxLength={100} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={closeTarget ? `关闭工单：${closeTarget.code}` : "关闭工单"}
        open={closeTarget !== null}
        onCancel={() => setCloseTarget(null)}
        onOk={submitClose}
        destroyOnHidden
      >
        <Form form={closeForm} layout="vertical">
          <Form.Item
            name="resolution"
            label="处理结果"
            rules={[{ required: true, message: "请填写处理结果" }]}
          >
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
          <Form.Item name="note" label="备注">
            <Input maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="工单详情"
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
                { key: "code", label: "工单号", children: detail.code },
                {
                  key: "status",
                  label: "状态",
                  children: STATUSES.find((item) => item.value === detail.status)?.label,
                },
                { key: "type", label: "类型", children: TYPES.find((item) => item.value === detail.work_order_type)?.label },
                {
                  key: "priority",
                  label: "优先级",
                  children:
                    PRIORITIES.find((item) => item.value === detail.priority)?.label ?? detail.priority,
                },
                { key: "assignee", label: "处理人", children: detail.assignee ?? "—" },
                { key: "reporter", label: "报告人", children: detail.reporter ?? "—" },
                {
                  key: "asset",
                  label: "资产",
                  children: detail.asset_id
                    ? `${detail.asset_no ?? ""} ${detail.asset_name ?? ""}`
                    : "—",
                },
                { key: "alert", label: "来源告警", children: detail.alert_title ?? "—" },
                {
                  key: "due",
                  label: "截止时间",
                  children: formatDateTime(detail.due_at),
                },
                {
                  key: "closed",
                  label: "关闭时间",
                  children: formatDateTime(detail.closed_at),
                },
              ]}
            />
            <div>
              <strong>问题描述</strong>
              <p>{detail.description ?? "—"}</p>
            </div>
            <div>
              <strong>处理结果</strong>
              <p>{detail.resolution ?? "—"}</p>
            </div>
            <div>
              <strong>关联事件</strong>
              {(detail.incidents ?? []).length === 0 ? (
                <p>暂无事件记录</p>
              ) : (
                (detail.incidents ?? []).map((incident) => (
                  <p key={incident.id}>
                    [{incident.status}] {incident.title}
                  </p>
                ))
              )}
            </div>
          </Space>
        ) : null}
      </Modal>
    </Space>
  );
}
