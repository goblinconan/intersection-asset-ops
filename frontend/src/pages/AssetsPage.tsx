/** 资产台账：建档、状态迁移、领用与归还，附生命周期追溯。 */

import { useMemo, useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Descriptions,
  Drawer,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tag,
  Timeline,
} from "antd";
import type { TableProps } from "antd";

import {
  ASSET_STATUS_LABELS,
  assetMasterApi,
  type Asset,
  type AssetDetail,
  type AssetStatus,
} from "../api/assetMaster";
import { errorMessage } from "../api/client";
import { useQuery } from "../api/useQuery";

const STATUS_COLOR: Record<AssetStatus, string> = {
  DRAFT: "default",
  REGISTERED: "blue",
  IN_STOCK: "cyan",
  ASSIGNED: "gold",
  INSTALLING: "purple",
  ACTIVE: "green",
  MAINTENANCE: "orange",
  RETIRED: "default",
  DISPOSED: "red",
};

const statusOptions = (Object.keys(ASSET_STATUS_LABELS) as AssetStatus[]).map((value) => ({
  value,
  label: ASSET_STATUS_LABELS[value],
}));

const EVENT_LABELS: Record<string, string> = {
  CREATE: "建档",
  UPDATE: "信息更新",
  TRANSITION: "状态迁移",
  ASSIGN: "领用",
  RETURN: "归还",
};

export default function AssetsPage() {
  const { message } = AntApp.useApp();
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<AssetStatus | undefined>();
  const [siteId, setSiteId] = useState<string | undefined>();
  const [assetModalOpen, setAssetModalOpen] = useState(false);
  const [editingAsset, setEditingAsset] = useState<Asset | null>(null);
  const [transitionOpen, setTransitionOpen] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);
  const [detail, setDetail] = useState<AssetDetail | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [assetForm] = Form.useForm();
  const [transitionForm] = Form.useForm();
  const [assignForm] = Form.useForm();

  const assets = useQuery(
    () => assetMasterApi.listAssets({ page, page_size: 10, keyword, status, site_id: siteId }),
    [page, keyword, status, siteId],
  );
  const siteOptions = useQuery(() => assetMasterApi.siteOptions(), []);
  const options = useQuery(() => assetMasterApi.modelOptions(), []);
  const orgOptions = useQuery(() => assetMasterApi.orgOptions(), []);
  const summary = useQuery(() => assetMasterApi.assetSummary(), []);

  const columns = useMemo<TableProps<Asset>["columns"]>(
    () => [
      { title: "资产编号", dataIndex: "asset_no", width: 160 },
      { title: "资产名称", dataIndex: "name" },
      { title: "分类", dataIndex: "category_name", width: 130 },
      { title: "型号", dataIndex: "model_label", width: 180 },
      { title: "安装位置", dataIndex: "site_name", width: 150 },
      {
        title: "状态",
        dataIndex: "status",
        width: 110,
        render: (value: AssetStatus) => (
          <Tag color={STATUS_COLOR[value]}>{ASSET_STATUS_LABELS[value]}</Tag>
        ),
      },
      { title: "责任人", dataIndex: "custodian", width: 110 },
      {
        title: "操作",
        width: 200,
        render: (_, record) => (
          <Space size={4}>
            <Button type="link" size="small" onClick={() => openDetail(record.id)}>
              详情
            </Button>
            <Button
              type="link"
              size="small"
              onClick={() => {
                setEditingAsset(record);
                assetForm.setFieldsValue(record);
                setAssetModalOpen(true);
              }}
            >
              编辑
            </Button>
            <Button
              type="link"
              size="small"
              onClick={() => {
                transitionForm.resetFields();
                transitionForm.setFieldsValue({ asset: `${record.asset_no} ${record.name}` });
                openTransition(record.id);
              }}
            >
              迁移
            </Button>
          </Space>
        ),
      },
    ],
    [assetForm, transitionForm],
  );

  async function openDetail(id: string) {
    try {
      const payload = await assetMasterApi.getAsset(id);
      setDetail(payload);
      setDrawerOpen(true);
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function openTransition(id: string) {
    try {
      const payload = await assetMasterApi.getAsset(id);
      setDetail(payload);
      transitionForm.setFieldsValue({ to_status: undefined, reason: undefined });
      setTransitionOpen(true);
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function submitAsset() {
    try {
      const values = await assetForm.validateFields();
      if (editingAsset) {
        await assetMasterApi.updateAsset(editingAsset.id, values);
        message.success("资产已更新");
      } else {
        await assetMasterApi.createAsset(values);
        message.success("资产已建档，初始状态为草稿");
      }
      setAssetModalOpen(false);
      assets.reload();
      summary.reload();
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  async function submitTransition() {
    if (!detail) {
      return;
    }
    try {
      const values = await transitionForm.validateFields();
      await assetMasterApi.transitionAsset(detail.id, {
        to_status: values.to_status,
        reason: values.reason,
      });
      message.success("状态迁移成功");
      setTransitionOpen(false);
      assets.reload();
      summary.reload();
      openDetail(detail.id);
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  async function submitAssign() {
    if (!detail) {
      return;
    }
    try {
      const values = await assignForm.validateFields();
      await assetMasterApi.assignAsset(detail.id, values);
      message.success("资产已领用");
      setAssignOpen(false);
      assignForm.resetFields();
      assets.reload();
      summary.reload();
      openDetail(detail.id);
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  async function submitReturn() {
    if (!detail) {
      return;
    }
    try {
      await assetMasterApi.returnAsset(detail.id, { note: "页面归还" });
      message.success("资产已归还");
      assets.reload();
      summary.reload();
      openDetail(detail.id);
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  return (
    <Card
      title="资产台账"
      extra={
        <Space>
          <Tag color="blue">资产总数 {summary.data?.total ?? 0}</Tag>
          <Button
            type="primary"
            onClick={() => {
              setEditingAsset(null);
              assetForm.resetFields();
              setAssetModalOpen(true);
            }}
          >
            新建资产
          </Button>
        </Space>
      }
    >
      <Space style={{ marginBottom: 16 }} wrap>
        <Input.Search
          allowClear
          placeholder="按资产编号、名称或序列号搜索"
          style={{ width: 300 }}
          onSearch={(value) => {
            setPage(1);
            setKeyword(value);
          }}
        />
        <Select
          allowClear
          placeholder="资产状态"
          style={{ width: 150 }}
          options={statusOptions}
          value={status}
          onChange={(value) => {
            setPage(1);
            setStatus(value);
          }}
        />
        <Select
          allowClear
          showSearch
          optionFilterProp="label"
          placeholder="安装路口"
          style={{ width: 220 }}
          value={siteId}
          options={(siteOptions.data ?? []).map((item) => ({
            value: item.id,
            label: `${item.code} ${item.name}`,
          }))}
          onChange={(value) => {
            setPage(1);
            setSiteId(value);
          }}
        />
      </Space>

      <Table
        rowKey="id"
        size="small"
        loading={assets.loading}
        columns={columns}
        dataSource={assets.data?.items ?? []}
        pagination={{
          current: page,
          pageSize: 10,
          total: assets.data?.total ?? 0,
          onChange: setPage,
        }}
      />

      <Modal
        title={editingAsset ? "编辑资产" : "新建资产"}
        open={assetModalOpen}
        onCancel={() => setAssetModalOpen(false)}
        onOk={submitAsset}
        width={640}
        destroyOnHidden
      >
        <Form form={assetForm} layout="vertical">
          {!editingAsset && (
            <Form.Item
              name="asset_no"
              label="资产编号"
              rules={[{ required: true, message: "请输入资产编号" }]}
            >
              <Input placeholder="例如 AS-TJ-0001" />
            </Form.Item>
          )}
          <Form.Item name="name" label="资产名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="serial_no" label="序列号">
            <Input maxLength={100} />
          </Form.Item>
          <Space size="middle" style={{ display: "flex" }}>
            <Form.Item name="category_id" label="设备分类" style={{ flex: 1 }}>
              <Select
                allowClear
                options={(options.data?.categories ?? []).map((item) => ({
                  value: item.id,
                  label: `${item.code} ${item.name}`,
                }))}
              />
            </Form.Item>
            <Form.Item name="model_id" label="设备型号" style={{ flex: 1 }}>
              <Select
                allowClear
                showSearch
                optionFilterProp="label"
                options={(options.data?.models ?? []).map((item) => ({
                  value: item.id,
                  label: `${item.vendor} ${item.model}`,
                }))}
              />
            </Form.Item>
          </Space>
          <Space size="middle" style={{ display: "flex" }}>
            <Form.Item name="site_id" label="安装路口" style={{ flex: 1 }}>
              <Select
                allowClear
                showSearch
                optionFilterProp="label"
                options={(siteOptions.data ?? []).map((item) => ({
                  value: item.id,
                  label: `${item.code} ${item.name}`,
                }))}
              />
            </Form.Item>
            <Form.Item name="organization_id" label="所属组织" style={{ flex: 1 }}>
              <Select
                allowClear
                options={(orgOptions.data?.organizations ?? []).map((item) => ({
                  value: item.id,
                  label: `${item.code} ${item.name}`,
                }))}
              />
            </Form.Item>
          </Space>
          <Space size="middle" style={{ display: "flex" }}>
            <Form.Item name="purchased_at" label="采购日期" style={{ flex: 1 }}>
              <Input placeholder="YYYY-MM-DD" />
            </Form.Item>
            <Form.Item name="warranty_end" label="质保截止" style={{ flex: 1 }}>
              <Input placeholder="YYYY-MM-DD" />
            </Form.Item>
          </Space>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="资产状态迁移"
        open={transitionOpen}
        onCancel={() => setTransitionOpen(false)}
        onOk={submitTransition}
        destroyOnHidden
      >
        <Form form={transitionForm} layout="vertical">
          <Form.Item name="asset" label="资产">
            <Input disabled />
          </Form.Item>
          <Form.Item
            name="to_status"
            label="目标状态"
            rules={[{ required: true, message: "请选择目标状态" }]}
          >
            <Select
              options={(detail?.allowed_transitions ?? []).map((value) => ({
                value,
                label: ASSET_STATUS_LABELS[value],
              }))}
            />
          </Form.Item>
          <Form.Item
            name="reason"
            label="迁移原因"
            rules={[{ required: true, min: 2, message: "请填写至少 2 个字的迁移原因" }]}
          >
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="资产领用"
        open={assignOpen}
        onCancel={() => setAssignOpen(false)}
        onOk={submitAssign}
        destroyOnHidden
      >
        <Form form={assignForm} layout="vertical">
          <Form.Item name="org_id" label="使用组织">
            <Select
              allowClear
              options={(orgOptions.data?.organizations ?? []).map((item) => ({
                value: item.id,
                label: `${item.code} ${item.name}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="custodian" label="责任人">
            <Input maxLength={100} />
          </Form.Item>
          <Form.Item name="note" label="备注">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title={detail ? `${detail.asset_no} ${detail.name}` : "资产详情"}
        width={680}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        extra={
          detail && (
            <Space>
              {detail.status === "IN_STOCK" && (
                <Button
                  size="small"
                  type="primary"
                  onClick={() => {
                    assignForm.resetFields();
                    setAssignOpen(true);
                  }}
                >
                  领用
                </Button>
              )}
              {detail.status === "ASSIGNED" && (
                <Button size="small" onClick={submitReturn}>
                  归还
                </Button>
              )}
            </Space>
          )
        }
      >
        {detail && (
          <Space direction="vertical" style={{ width: "100%" }} size="middle">
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="状态">
                <Tag color={STATUS_COLOR[detail.status]}>{ASSET_STATUS_LABELS[detail.status]}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="分类">{detail.category_name ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="型号">{detail.model_label ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="序列号">{detail.serial_no ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="安装路口">{detail.site_name ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="机房">{detail.room_name ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="机柜">{detail.rack_name ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="责任人">{detail.custodian ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="采购日期">{detail.purchased_at ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="质保截止">{detail.warranty_end ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="安装时间">{detail.installed_at ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="所属组织">
                {detail.organization_name ?? "-"}
              </Descriptions.Item>
            </Descriptions>

            <Card size="small" title="生命周期">
              <Timeline
                items={detail.events.map((event) => ({
                  color: event.event_type === "TRANSITION" ? "blue" : "gray",
                  children: (
                    <div>
                      <strong>{EVENT_LABELS[event.event_type] ?? event.event_type}</strong>
                      {event.from_status && event.to_status && (
                        <span>
                          ：{ASSET_STATUS_LABELS[event.from_status as AssetStatus]} →{" "}
                          {ASSET_STATUS_LABELS[event.to_status as AssetStatus]}
                        </span>
                      )}
                      <div style={{ color: "#888" }}>
                        {event.operator ?? "-"} · {event.occurred_at}
                      </div>
                      {event.reason && <div>{event.reason}</div>}
                    </div>
                  ),
                }))}
              />
            </Card>

            <Card size="small" title="领用记录">
              <Table
                rowKey="id"
                size="small"
                pagination={false}
                dataSource={detail.assignments}
                columns={[
                  { title: "组织", dataIndex: "org_name" },
                  { title: "责任人", dataIndex: "custodian" },
                  { title: "状态", dataIndex: "status" },
                  { title: "领用时间", dataIndex: "assigned_at" },
                  { title: "归还时间", dataIndex: "returned_at" },
                ]}
                locale={{ emptyText: "暂无领用记录" }}
              />
            </Card>
          </Space>
        )}
      </Drawer>
    </Card>
  );
}
