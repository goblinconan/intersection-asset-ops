/** 自动化执行（P4）：模板维护、执行申请、审批与结果登记。 */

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
  Tabs,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import { assetMasterApi } from "../api/assetMaster";
import { automationApi, type AutomationExecution, type AutomationTemplate } from "../api/automation";
import { errorMessage } from "../api/client";
import { useQuery } from "../api/useQuery";
import { formatDateTime } from "../utils/format";

const ACTION_TYPES = [
  { value: "CONFIG_PUSH", label: "配置下发" },
  { value: "SCRIPT", label: "脚本执行" },
  { value: "PATCH_UPGRADE", label: "补丁升级" },
  { value: "HEALTH_CHECK", label: "健康巡检" },
];

const RISK_LEVELS = [
  { value: "LOW", label: "低" },
  { value: "MEDIUM", label: "中" },
  { value: "HIGH", label: "高" },
];

const RISK_COLOR: Record<string, string> = {
  LOW: "green",
  MEDIUM: "orange",
  HIGH: "magenta",
};

const STATUSES = [
  { value: "PENDING_APPROVAL", label: "待审批" },
  { value: "APPROVED", label: "已通过" },
  { value: "REJECTED", label: "已驳回" },
  { value: "RUNNING", label: "执行中" },
  { value: "SUCCEEDED", label: "成功" },
  { value: "FAILED", label: "失败" },
  { value: "CANCELLED", label: "已取消" },
];

const STATUS_COLOR: Record<string, string> = {
  PENDING_APPROVAL: "orange",
  APPROVED: "blue",
  REJECTED: "red",
  RUNNING: "processing",
  SUCCEEDED: "green",
  FAILED: "red",
  CANCELLED: "default",
};

export default function AutomationPage() {
  const { message, modal } = AntApp.useApp();
  const [tab, setTab] = useState("executions");
  const [execPage, setExecPage] = useState(1);
  const [execStatus, setExecStatus] = useState<string | undefined>();
  const [tplPage, setTplPage] = useState(1);
  const [createExecOpen, setCreateExecOpen] = useState(false);
  const [createTplOpen, setCreateTplOpen] = useState(false);
  const [rejectTarget, setRejectTarget] = useState<AutomationExecution | null>(null);
  const [finishTarget, setFinishTarget] = useState<AutomationExecution | null>(null);
  const [detail, setDetail] = useState<AutomationExecution | null>(null);
  const [execForm] = Form.useForm();
  const [tplForm] = Form.useForm();
  const [rejectForm] = Form.useForm();
  const [finishForm] = Form.useForm();

  const summary = useQuery(() => automationApi.executionSummary(), []);
  const executions = useQuery(
    () => automationApi.executions({ page: execPage, page_size: 10, status: execStatus }),
    [execPage, execStatus],
  );
  const templates = useQuery(
    () => automationApi.templates({ page: tplPage, page_size: 10 }),
    [tplPage],
  );
  const templateOptionsData = useQuery(() => automationApi.templateOptions(), []);
  const assets = useQuery(() => assetMasterApi.assetOptions(), []);

  const templateOptions = (templateOptionsData.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.code ?? ""} ${item.name ?? ""}`,
  }));
  const assetOptions = (assets.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.asset_no ?? ""} ${item.name ?? ""}`,
  }));

  function refresh() {
    executions.reload();
    summary.reload();
  }

  async function submitExecution() {
    try {
      const values = await execForm.validateFields();
      await automationApi.createExecution(values);
      message.success("执行申请已提交，等待审批");
      setCreateExecOpen(false);
      execForm.resetFields();
      refresh();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitTemplate() {
    try {
      const values = await tplForm.validateFields();
      await automationApi.createTemplate(values);
      message.success("模板已创建");
      setCreateTplOpen(false);
      tplForm.resetFields();
      templates.reload();
      templateOptionsData.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function approve(record: AutomationExecution) {
    try {
      await automationApi.approve(record.id);
      message.success("执行申请已通过");
      refresh();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function submitReject() {
    if (!rejectTarget) return;
    try {
      const values = await rejectForm.validateFields();
      await automationApi.reject(rejectTarget.id, values);
      message.success("执行申请已驳回");
      setRejectTarget(null);
      rejectForm.resetFields();
      refresh();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  function cancel(record: AutomationExecution) {
    modal.confirm({
      title: "取消执行申请",
      content: `确认取消 ${record.code}？`,
      okText: "取消申请",
      cancelText: "返回",
      onOk: async () => {
        try {
          await automationApi.cancel(record.id);
          message.success("执行申请已取消");
          refresh();
        } catch (error) {
          message.error(errorMessage(error));
        }
      },
    });
  }

  async function start(record: AutomationExecution) {
    try {
      await automationApi.start(record.id);
      message.success("已登记执行开始");
      refresh();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function submitFinish() {
    if (!finishTarget) return;
    try {
      const values = await finishForm.validateFields();
      await automationApi.finish(finishTarget.id, values);
      message.success("执行结果已登记");
      setFinishTarget(null);
      finishForm.resetFields();
      refresh();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function toggleTemplate(record: AutomationTemplate) {
    try {
      await automationApi.updateTemplate(record.id, {
        status: record.status === "ACTIVE" ? "DISABLED" : "ACTIVE",
      });
      templates.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  const executionColumns: TableProps<AutomationExecution>["columns"] = [
    { title: "申请号", dataIndex: "code", width: 180 },
    {
      title: "标题",
      dataIndex: "title",
      ellipsis: true,
      render: (value: string, record) => (
        <Button type="link" size="small" style={{ padding: 0 }} onClick={() => setDetail(record)}>
          {value}
        </Button>
      ),
    },
    {
      title: "模板",
      dataIndex: "template_name",
      width: 150,
      render: (value: string | null) => value ?? "—",
    },
    {
      title: "风险",
      dataIndex: "risk_level",
      width: 80,
      render: (value: string | null) =>
        value ? (
          <Tag color={RISK_COLOR[value]}>
            {RISK_LEVELS.find((item) => item.value === value)?.label ?? value}
          </Tag>
        ) : (
          "—"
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
    { title: "申请人", dataIndex: "requested_by", width: 100 },
    {
      title: "申请时间",
      dataIndex: "created_at",
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "操作",
      width: 230,
      render: (_, record) => (
        <Space size={0}>
          {record.status === "PENDING_APPROVAL" ? (
            <>
              <Button type="link" size="small" onClick={() => approve(record)}>
                通过
              </Button>
              <Button
                type="link"
                size="small"
                danger
                onClick={() => {
                  rejectForm.resetFields();
                  setRejectTarget(record);
                }}
              >
                驳回
              </Button>
            </>
          ) : null}
          {record.status === "APPROVED" ? (
            <Button type="link" size="small" onClick={() => start(record)}>
              开始执行
            </Button>
          ) : null}
          {record.status === "RUNNING" ? (
            <Button
              type="link"
              size="small"
              onClick={() => {
                finishForm.resetFields();
                finishForm.setFieldsValue({ status: "SUCCEEDED" });
                setFinishTarget(record);
              }}
            >
              登记结果
            </Button>
          ) : null}
          {record.status === "PENDING_APPROVAL" || record.status === "APPROVED" ? (
            <Button type="link" size="small" onClick={() => cancel(record)}>
              取消
            </Button>
          ) : null}
          <Button type="link" size="small" onClick={() => setDetail(record)}>
            详情
          </Button>
        </Space>
      ),
    },
  ];

  const templateColumns: TableProps<AutomationTemplate>["columns"] = [
    { title: "编码", dataIndex: "code", width: 170 },
    { title: "名称", dataIndex: "name" },
    {
      title: "动作类型",
      dataIndex: "action_type",
      width: 110,
      render: (value: string) => ACTION_TYPES.find((item) => item.value === value)?.label ?? value,
    },
    {
      title: "风险",
      dataIndex: "risk_level",
      width: 80,
      render: (value: string) => (
        <Tag color={RISK_COLOR[value]}>
          {RISK_LEVELS.find((item) => item.value === value)?.label ?? value}
        </Tag>
      ),
    },
    { title: "适用范围", dataIndex: "target_scope", ellipsis: true },
    { title: "执行次数", dataIndex: "execution_count", width: 90 },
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
        <Button type="link" size="small" onClick={() => toggleTemplate(record)}>
          {record.status === "ACTIVE" ? "停用" : "启用"}
        </Button>
      ),
    },
  ];

  const byStatus = summary.data?.by_status ?? {};

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card title="自动化总览">
        <Space size="large" wrap>
          <Statistic title="执行总数" value={summary.data?.total ?? 0} />
          <Statistic
            title="待审批"
            value={summary.data?.pending_approval ?? 0}
            valueStyle={{ color: "#d46b08" }}
          />
          <Statistic title="已通过" value={byStatus.APPROVED ?? 0} />
          <Statistic title="执行中" value={byStatus.RUNNING ?? 0} />
          <Statistic title="成功" value={byStatus.SUCCEEDED ?? 0} valueStyle={{ color: "#389e0d" }} />
          <Statistic title="失败" value={byStatus.FAILED ?? 0} valueStyle={{ color: "#cf1322" }} />
        </Space>
      </Card>

      <Card>
        <Tabs
          activeKey={tab}
          onChange={setTab}
          items={[
            {
              key: "executions",
              label: "执行申请",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Space wrap style={{ justifyContent: "space-between", width: "100%" }}>
                    <Select
                      allowClear
                      placeholder="按状态筛选"
                      style={{ width: 150 }}
                      options={STATUSES}
                      value={execStatus}
                      onChange={(value) => {
                        setExecPage(1);
                        setExecStatus(value);
                      }}
                    />
                    <Button
                      type="primary"
                      onClick={() => {
                        execForm.resetFields();
                        setCreateExecOpen(true);
                      }}
                    >
                      提交执行申请
                    </Button>
                  </Space>
                  <Table
                    rowKey="id"
                    size="small"
                    loading={executions.loading}
                    columns={executionColumns}
                    dataSource={executions.data?.items ?? []}
                    pagination={{
                      current: execPage,
                      pageSize: 10,
                      total: executions.data?.total ?? 0,
                      onChange: setExecPage,
                    }}
                  />
                </Space>
              ),
            },
            {
              key: "templates",
              label: "自动化模板",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <Space style={{ justifyContent: "flex-end", width: "100%" }}>
                    <Button
                      type="primary"
                      onClick={() => {
                        tplForm.resetFields();
                        tplForm.setFieldsValue({ action_type: "CONFIG_PUSH", risk_level: "MEDIUM" });
                        setCreateTplOpen(true);
                      }}
                    >
                      新建模板
                    </Button>
                  </Space>
                  <Table
                    rowKey="id"
                    size="small"
                    loading={templates.loading}
                    columns={templateColumns}
                    dataSource={templates.data?.items ?? []}
                    pagination={{
                      current: tplPage,
                      pageSize: 10,
                      total: templates.data?.total ?? 0,
                      onChange: setTplPage,
                    }}
                  />
                </Space>
              ),
            },
          ]}
        />
      </Card>

      <Modal
        title="提交执行申请"
        open={createExecOpen}
        onCancel={() => setCreateExecOpen(false)}
        onOk={submitExecution}
        destroyOnHidden
      >
        <Form form={execForm} layout="vertical">
          <Form.Item name="template_id" label="自动化模板">
            <Select allowClear showSearch optionFilterProp="label" options={templateOptions} />
          </Form.Item>
          <Form.Item name="asset_id" label="目标资产">
            <Select allowClear showSearch optionFilterProp="label" options={assetOptions} />
          </Form.Item>
          <Form.Item name="title" label="执行标题" rules={[{ required: true, message: "请输入标题" }]}>
            <Input maxLength={300} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="新建自动化模板"
        open={createTplOpen}
        onCancel={() => setCreateTplOpen(false)}
        onOk={submitTemplate}
        destroyOnHidden
      >
        <Form form={tplForm} layout="vertical">
          <Form.Item name="code" label="编码" rules={[{ required: true, message: "请输入编码" }]}>
            <Input placeholder="例如 CFG-VLAN" maxLength={50} />
          </Form.Item>
          <Form.Item name="name" label="名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input maxLength={200} />
          </Form.Item>
          <Form.Item name="action_type" label="动作类型" rules={[{ required: true }]}>
            <Select options={ACTION_TYPES} />
          </Form.Item>
          <Form.Item name="risk_level" label="风险等级" rules={[{ required: true }]}>
            <Select options={RISK_LEVELS} />
          </Form.Item>
          <Form.Item name="target_scope" label="适用范围">
            <Input maxLength={200} />
          </Form.Item>
          <Form.Item name="content" label="动作内容">
            <Input.TextArea rows={3} maxLength={4000} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={rejectTarget ? `驳回：${rejectTarget.code}` : "驳回执行申请"}
        open={rejectTarget !== null}
        onCancel={() => setRejectTarget(null)}
        onOk={submitReject}
        destroyOnHidden
      >
        <Form form={rejectForm} layout="vertical">
          <Form.Item name="note" label="驳回原因" rules={[{ required: true, message: "请填写驳回原因" }]}>
            <Input.TextArea rows={3} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={finishTarget ? `登记结果：${finishTarget.code}` : "登记执行结果"}
        open={finishTarget !== null}
        onCancel={() => setFinishTarget(null)}
        onOk={submitFinish}
        destroyOnHidden
      >
        <Form form={finishForm} layout="vertical">
          <Form.Item name="status" label="执行结果" rules={[{ required: true }]}>
            <Select
              options={[
                { value: "SUCCEEDED", label: "成功" },
                { value: "FAILED", label: "失败" },
              ]}
            />
          </Form.Item>
          <Form.Item name="result" label="结果说明">
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="执行详情"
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
                { key: "code", label: "申请号", children: detail.code },
                {
                  key: "status",
                  label: "状态",
                  children: STATUSES.find((item) => item.value === detail.status)?.label,
                },
                { key: "template", label: "模板", children: detail.template_name ?? "—" },
                {
                  key: "risk",
                  label: "风险",
                  children: detail.risk_level
                    ? RISK_LEVELS.find((item) => item.value === detail.risk_level)?.label
                    : "—",
                },
                {
                  key: "asset",
                  label: "目标资产",
                  children: detail.asset_id
                    ? `${detail.asset_no ?? ""} ${detail.asset_name ?? ""}`
                    : "—",
                },
                { key: "requested", label: "申请人", children: detail.requested_by ?? "—" },
                { key: "approved", label: "审批人", children: detail.approved_by ?? "—" },
                {
                  key: "approved_at",
                  label: "审批时间",
                  children: formatDateTime(detail.approved_at),
                },
                {
                  key: "executed_at",
                  label: "开始执行",
                  children: formatDateTime(detail.executed_at),
                },
                {
                  key: "finished_at",
                  label: "完成时间",
                  children: formatDateTime(detail.finished_at),
                },
              ]}
            />
            <div>
              <strong>结果说明</strong>
              <p>{detail.result ?? "—"}</p>
            </div>
          </Space>
        ) : null}
      </Modal>
    </Space>
  );
}
