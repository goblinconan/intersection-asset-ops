/** 拓扑（P2）：设备接口、链路与基础拓扑图。 */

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
  Table,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import { assetMasterApi } from "../api/assetMaster";
import { errorMessage } from "../api/client";
import {
  networkApi,
  type TopologyInterface,
  type TopologyLink,
} from "../api/networkResources";
import { useQuery } from "../api/useQuery";

const LINK_STATUS = [
  { value: "PLANNED", label: "已规划" },
  { value: "UP", label: "连通" },
  { value: "DOWN", label: "断开" },
  { value: "DISABLED", label: "停用" },
];

const INTERFACE_STATUS = [
  { value: "UP", label: "UP" },
  { value: "DOWN", label: "DOWN" },
  { value: "DISABLED", label: "停用" },
];

function statusColor(status: string) {
  if (status === "UP" || status === "ACTIVE") return "green";
  if (status === "DOWN") return "red";
  if (status === "PLANNED") return "blue";
  return "default";
}

export default function TopologyPage() {
  const { message } = AntApp.useApp();
  const [interfacePage, setInterfacePage] = useState(1);
  const [linkPage, setLinkPage] = useState(1);
  const [interfaceOpen, setInterfaceOpen] = useState(false);
  const [linkOpen, setLinkOpen] = useState(false);
  const [interfaceForm] = Form.useForm();
  const [linkForm] = Form.useForm();

  const assets = useQuery(() => assetMasterApi.assetOptions(), []);
  const interfaces = useQuery(
    () => networkApi.interfaces({ page: interfacePage, page_size: 10 }),
    [interfacePage],
  );
  const links = useQuery(() => networkApi.links({ page: linkPage, page_size: 10 }), [linkPage]);
  const graph = useQuery(() => networkApi.graph(), []);

  const assetOptions = (assets.data ?? []).map((item) => ({
    value: item.id,
    label: `${item.asset_no} ${item.name}`,
  }));
  const interfaceOptions = (interfaces.data?.items ?? []).map((item) => ({
    value: item.id,
    label: `${item.asset_name ?? ""} ${item.name}`,
  }));

  async function submitInterface() {
    try {
      const values = await interfaceForm.validateFields();
      await networkApi.createInterface(values);
      message.success("接口已创建");
      setInterfaceOpen(false);
      interfaceForm.resetFields();
      interfaces.reload();
      graph.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function submitLink() {
    try {
      const values = await linkForm.validateFields();
      await networkApi.createLink(values);
      message.success("链路已创建");
      setLinkOpen(false);
      linkForm.resetFields();
      links.reload();
      graph.reload();
    } catch (error) {
      if (error instanceof Error) message.error(errorMessage(error));
    }
  }

  async function toggleLink(link: TopologyLink) {
    try {
      await networkApi.updateLink(link.id, { status: link.status === "UP" ? "DOWN" : "UP" });
      links.reload();
      graph.reload();
    } catch (error) {
      message.error(errorMessage(error));
    }
  }

  const interfaceColumns: TableProps<TopologyInterface>["columns"] = [
    { title: "资产", dataIndex: "asset_name" },
    { title: "接口", dataIndex: "name", width: 140 },
    { title: "MAC", dataIndex: "mac", width: 160 },
    { title: "速率(Mbps)", dataIndex: "speed_mbps", width: 110 },
    {
      title: "状态",
      dataIndex: "status",
      width: 90,
      render: (value: string) => <Tag color={statusColor(value)}>{value}</Tag>,
    },
  ];

  const linkColumns: TableProps<TopologyLink>["columns"] = [
    {
      title: "A 端",
      render: (_, record) => `${record.a_asset_name ?? ""} ${record.a_interface_name ?? ""}`,
    },
    {
      title: "B 端",
      render: (_, record) => `${record.b_asset_name ?? ""} ${record.b_interface_name ?? ""}`,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => <Tag color={statusColor(value)}>{value}</Tag>,
    },
    {
      title: "操作",
      width: 100,
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => toggleLink(record)}>
          {record.status === "UP" ? "断开" : "连通"}
        </Button>
      ),
    },
  ];

  const nodes = graph.data?.nodes ?? [];
  const edges = graph.data?.edges ?? [];
  const positions = new Map<string, { x: number; y: number }>(
    nodes.map((node, index): [string, { x: number; y: number }] => {
      const angle = (2 * Math.PI * index) / Math.max(nodes.length, 1);
      return [node.id, { x: 320 + 220 * Math.cos(angle), y: 200 + 150 * Math.sin(angle) }];
    }),
  );

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card
        title="拓扑图"
        extra={
          <Space>
            <Tag>节点 {nodes.length}</Tag>
            <Tag>链路 {edges.length}</Tag>
          </Space>
        }
      >
        {nodes.length === 0 ? (
          <div style={{ color: "#888" }}>暂无拓扑数据，请先为资产创建接口并连接链路。</div>
        ) : (
          <svg width="100%" height="400" viewBox="0 0 640 400" role="img" aria-label="拓扑图">
            {edges.map((edge) => {
              const source = positions.get(edge.source);
              const target = positions.get(edge.target);
              if (!source || !target) return null;
              return (
                <g key={edge.id}>
                  <line
                    x1={source.x}
                    y1={source.y}
                    x2={target.x}
                    y2={target.y}
                    stroke={edge.status === "UP" ? "#1677ff" : "#bbb"}
                    strokeWidth={2}
                  />
                  <text
                    x={(source.x + target.x) / 2}
                    y={(source.y + target.y) / 2 - 4}
                    fontSize="10"
                    fill="#666"
                    textAnchor="middle"
                  >
                    {edge.source_interface} ↔ {edge.target_interface}
                  </text>
                </g>
              );
            })}
            {nodes.map((node) => {
              const point = positions.get(node.id);
              if (!point) return null;
              return (
                <g key={node.id}>
                  <circle cx={point.x} cy={point.y} r={26} fill="#e6f4ff" stroke="#1677ff" />
                  <text x={point.x} y={point.y + 45} fontSize="12" textAnchor="middle" fill="#333">
                    {node.label}
                  </text>
                  <text x={point.x} y={point.y + 4} fontSize="10" textAnchor="middle" fill="#1677ff">
                    {node.interfaces.length} 口
                  </text>
                </g>
              );
            })}
          </svg>
        )}
      </Card>

      <Card
        title="设备接口"
        extra={
          <Button
            type="primary"
            onClick={() => {
              interfaceForm.resetFields();
              interfaceForm.setFieldsValue({ status: "UP" });
              setInterfaceOpen(true);
            }}
          >
            新建接口
          </Button>
        }
      >
        <Table
          rowKey="id"
          size="small"
          loading={interfaces.loading}
          columns={interfaceColumns}
          dataSource={interfaces.data?.items ?? []}
          pagination={{
            current: interfacePage,
            pageSize: 10,
            total: interfaces.data?.total ?? 0,
            onChange: setInterfacePage,
          }}
        />
      </Card>

      <Card
        title="链路"
        extra={
          <Button
            type="primary"
            onClick={() => {
              linkForm.resetFields();
              linkForm.setFieldsValue({ status: "PLANNED" });
              setLinkOpen(true);
            }}
          >
            新建链路
          </Button>
        }
      >
        <Table
          rowKey="id"
          size="small"
          loading={links.loading}
          columns={linkColumns}
          dataSource={links.data?.items ?? []}
          pagination={{
            current: linkPage,
            pageSize: 10,
            total: links.data?.total ?? 0,
            onChange: setLinkPage,
          }}
        />
      </Card>

      <Modal
        title="新建设备接口"
        open={interfaceOpen}
        onCancel={() => setInterfaceOpen(false)}
        onOk={submitInterface}
        destroyOnHidden
      >
        <Form form={interfaceForm} layout="vertical">
          <Form.Item name="asset_id" label="资产" rules={[{ required: true, message: "请选择资产" }]}>
            <Select showSearch optionFilterProp="label" options={assetOptions} />
          </Form.Item>
          <Form.Item name="name" label="接口名" rules={[{ required: true, message: "请输入接口名" }]}>
            <Input placeholder="例如 Gi0/1" />
          </Form.Item>
          <Form.Item name="mac" label="MAC 地址">
            <Input maxLength={32} />
          </Form.Item>
          <Form.Item name="speed_mbps" label="速率(Mbps)">
            <InputNumber min={10} max={800000} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={INTERFACE_STATUS} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="新建链路"
        open={linkOpen}
        onCancel={() => setLinkOpen(false)}
        onOk={submitLink}
        destroyOnHidden
      >
        <Form form={linkForm} layout="vertical">
          <Form.Item name="a_interface_id" label="A 端接口" rules={[{ required: true, message: "请选择接口" }]}>
            <Select showSearch optionFilterProp="label" options={interfaceOptions} />
          </Form.Item>
          <Form.Item name="b_interface_id" label="B 端接口" rules={[{ required: true, message: "请选择接口" }]}>
            <Select showSearch optionFilterProp="label" options={interfaceOptions} />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={LINK_STATUS} />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}
