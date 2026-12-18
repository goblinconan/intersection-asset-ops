/** 路口与位置管理：路口、机房、机柜三级位置台账。 */

import { useMemo, useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import {
  assetMasterApi,
  type Rack,
  type Site,
  type SiteDetail,
} from "../api/assetMaster";
import { errorMessage } from "../api/client";
import { useQuery } from "../api/useQuery";

const SITE_STATUS = [
  { value: "PLANNING", label: "规划中" },
  { value: "ACTIVE", label: "已启用" },
  { value: "SUSPENDED", label: "暂停" },
  { value: "DISABLED", label: "停用" },
];

const STATUS_COLOR: Record<string, string> = {
  PLANNING: "blue",
  ACTIVE: "green",
  SUSPENDED: "orange",
  DISABLED: "default",
};

export default function SitesPage() {
  const { message } = AntApp.useApp();
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string | undefined>();
  const [siteModalOpen, setSiteModalOpen] = useState(false);
  const [editingSite, setEditingSite] = useState<Site | null>(null);
  const [detail, setDetail] = useState<SiteDetail | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [roomModalOpen, setRoomModalOpen] = useState(false);
  const [rackModalOpen, setRackModalOpen] = useState(false);
  const [activeRoomId, setActiveRoomId] = useState<string | null>(null);
  const [siteForm] = Form.useForm();
  const [roomForm] = Form.useForm();
  const [rackForm] = Form.useForm();

  const sites = useQuery(
    () => assetMasterApi.listSites({ page, page_size: 10, keyword, status }),
    [page, keyword, status],
  );
  const options = useQuery(() => assetMasterApi.orgOptions(), []);

  const columns = useMemo<TableProps<Site>["columns"]>(
    () => [
      { title: "路口编码", dataIndex: "code", width: 150 },
      { title: "路口名称", dataIndex: "name" },
      { title: "区域", dataIndex: "region_name", width: 150 },
      {
        title: "状态",
        dataIndex: "status",
        width: 100,
        render: (value: string) => (
          <Tag color={STATUS_COLOR[value]}>
            {SITE_STATUS.find((item) => item.value === value)?.label ?? value}
          </Tag>
        ),
      },
      { title: "机房", dataIndex: "room_count", width: 80 },
      { title: "资产", dataIndex: "asset_count", width: 80 },
      {
        title: "操作",
        width: 180,
        render: (_, record) => (
          <Space size={4}>
            <Button type="link" size="small" onClick={() => openDetail(record.id)}>
              详情
            </Button>
            <Button
              type="link"
              size="small"
              onClick={() => {
                setEditingSite(record);
                siteForm.setFieldsValue(record);
                setSiteModalOpen(true);
              }}
            >
              编辑
            </Button>
          </Space>
        ),
      },
    ],
    [siteForm],
  );

  async function openDetail(id: string) {
    try {
      const payload = await assetMasterApi.getSite(id);
      setDetail(payload);
      setDrawerOpen(true);
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  async function submitSite() {
    try {
      const values = await siteForm.validateFields();
      if (editingSite) {
        await assetMasterApi.updateSite(editingSite.id, values);
        message.success("路口已更新");
      } else {
        await assetMasterApi.createSite(values);
        message.success("路口已创建");
      }
      setSiteModalOpen(false);
      sites.reload();
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  async function submitRoom() {
    if (!detail) {
      return;
    }
    try {
      const values = await roomForm.validateFields();
      await assetMasterApi.createRoom(detail.id, values);
      message.success("机房已创建");
      setRoomModalOpen(false);
      roomForm.resetFields();
      openDetail(detail.id);
      sites.reload();
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  async function submitRack() {
    if (!detail || !activeRoomId) {
      return;
    }
    try {
      const values = await rackForm.validateFields();
      await assetMasterApi.createRack(detail.id, activeRoomId, values);
      message.success("机柜已创建");
      setRackModalOpen(false);
      rackForm.resetFields();
      openDetail(detail.id);
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  const rackColumns: TableProps<Rack>["columns"] = [
    { title: "机柜编码", dataIndex: "rack_code", width: 140 },
    { title: "名称", dataIndex: "name" },
    { title: "U 高", dataIndex: "u_height", width: 80 },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: string) => (value === "ACTIVE" ? "启用" : "停用"),
    },
  ];

  return (
    <Card
      title="路口与位置"
      extra={
        <Button
          type="primary"
          onClick={() => {
            setEditingSite(null);
            siteForm.resetFields();
            siteForm.setFieldsValue({ status: "PLANNING" });
            setSiteModalOpen(true);
          }}
        >
          新建路口
        </Button>
      }
    >
      <Space style={{ marginBottom: 16 }} wrap>
        <Input.Search
          allowClear
          placeholder="按编码或名称搜索路口"
          style={{ width: 280 }}
          onSearch={(value) => {
            setPage(1);
            setKeyword(value);
          }}
        />
        <Select
          allowClear
          placeholder="路口状态"
          style={{ width: 160 }}
          options={SITE_STATUS}
          value={status}
          onChange={(value) => {
            setPage(1);
            setStatus(value);
          }}
        />
      </Space>
      <Table
        rowKey="id"
        size="small"
        loading={sites.loading}
        columns={columns}
        dataSource={sites.data?.items ?? []}
        pagination={{
          current: page,
          pageSize: 10,
          total: sites.data?.total ?? 0,
          onChange: setPage,
        }}
      />

      <Modal
        title={editingSite ? "编辑路口" : "新建路口"}
        open={siteModalOpen}
        onCancel={() => setSiteModalOpen(false)}
        onOk={submitSite}
        destroyOnHidden
      >
        <Form form={siteForm} layout="vertical">
          {!editingSite && (
            <Form.Item
              name="code"
              label="路口编码"
              rules={[{ required: true, message: "请输入路口编码" }]}
            >
              <Input placeholder="例如 TJ-HP-0001" />
            </Form.Item>
          )}
          <Form.Item name="name" label="路口名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input />
          </Form.Item>
          <Space size="middle" style={{ display: "flex" }}>
            <Form.Item name="longitude" label="经度" style={{ flex: 1 }}>
              <InputNumber min={-180} max={180} step={0.000001} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="latitude" label="纬度" style={{ flex: 1 }}>
              <InputNumber min={-90} max={90} step={0.000001} style={{ width: "100%" }} />
            </Form.Item>
          </Space>
          <Form.Item name="region_id" label="所属区域">
            <Select
              allowClear
              options={(options.data?.regions ?? []).map((item) => ({
                value: item.id,
                label: `${item.code} ${item.name}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="organization_id" label="所属组织">
            <Select
              allowClear
              options={(options.data?.organizations ?? []).map((item) => ({
                value: item.id,
                label: `${item.code} ${item.name}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={SITE_STATUS} />
          </Form.Item>
          <Form.Item name="address" label="地址">
            <Input maxLength={300} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title={detail ? `${detail.code} ${detail.name}` : "路口详情"}
        width={640}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        extra={
          <Button
            type="primary"
            size="small"
            onClick={() => {
              roomForm.resetFields();
              roomForm.setFieldsValue({ status: "ACTIVE" });
              setRoomModalOpen(true);
            }}
          >
            新建机房
          </Button>
        }
      >
        {detail && (
          <Space direction="vertical" style={{ width: "100%" }} size="middle">
            <Descriptions size="small" column={2} bordered>
              <Descriptions.Item label="区域">{detail.region_name ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="组织">{detail.organization_name ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="经度">{detail.longitude ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="纬度">{detail.latitude ?? "-"}</Descriptions.Item>
              <Descriptions.Item label="地址" span={2}>
                {detail.address ?? "-"}
              </Descriptions.Item>
              <Descriptions.Item label="资产总数">{detail.asset_summary.total}</Descriptions.Item>
              <Descriptions.Item label="机房数">{detail.rooms.length}</Descriptions.Item>
            </Descriptions>
            {detail.rooms.map((room) => (
              <Card
                key={room.id}
                size="small"
                title={`${room.room_code} ${room.name ?? ""}`}
                extra={
                  <Button
                    type="link"
                    size="small"
                    onClick={() => {
                      setActiveRoomId(room.id);
                      rackForm.resetFields();
                      rackForm.setFieldsValue({ u_height: 42, status: "ACTIVE" });
                      setRackModalOpen(true);
                    }}
                  >
                    新建机柜
                  </Button>
                }
              >
                <Table
                  rowKey="id"
                  size="small"
                  pagination={false}
                  columns={rackColumns}
                  dataSource={room.racks ?? []}
                  locale={{ emptyText: "该机房暂无机柜" }}
                />
              </Card>
            ))}
            {detail.rooms.length === 0 && <Card size="small">该路口暂无机房</Card>}
          </Space>
        )}
      </Drawer>

      <Modal
        title="新建机房"
        open={roomModalOpen}
        onCancel={() => setRoomModalOpen(false)}
        onOk={submitRoom}
        destroyOnHidden
      >
        <Form form={roomForm} layout="vertical">
          <Form.Item
            name="room_code"
            label="机房编码"
            rules={[{ required: true, message: "请输入机房编码" }]}
          >
            <Input placeholder="例如 R-01" />
          </Form.Item>
          <Form.Item name="name" label="机房名称">
            <Input />
          </Form.Item>
          <Form.Item name="floor" label="所在楼层">
            <Input maxLength={30} />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select
              options={[
                { value: "ACTIVE", label: "启用" },
                { value: "DISABLED", label: "停用" },
              ]}
            />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="新建机柜"
        open={rackModalOpen}
        onCancel={() => setRackModalOpen(false)}
        onOk={submitRack}
        destroyOnHidden
      >
        <Form form={rackForm} layout="vertical">
          <Form.Item
            name="rack_code"
            label="机柜编码"
            rules={[{ required: true, message: "请输入机柜编码" }]}
          >
            <Input placeholder="例如 RK-01" />
          </Form.Item>
          <Form.Item name="name" label="机柜名称">
            <Input />
          </Form.Item>
          <Form.Item name="u_height" label="U 高">
            <InputNumber min={1} max={60} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select
              options={[
                { value: "ACTIVE", label: "启用" },
                { value: "DISABLED", label: "停用" },
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
