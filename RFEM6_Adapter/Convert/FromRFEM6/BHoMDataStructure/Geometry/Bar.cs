/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */
using System;
using System.Collections.Generic;
using System.Linq;

using BH.oM.Adapter;
using BH.oM.Geometry;
using BH.oM.Structure.Elements;
using BH.oM.Structure.SectionProperties;
using BH.Engine.Adapter;
using BH.Engine.Geometry;
using BH.Engine.Spatial;
using BH.oM.Adapters.RFEM6;
using BH.oM.Adapters.RFEM6.Fragments;
using BH.oM.Adapters.RFEM6.Fragments.Enums;
using BH.oM.Adapters.RFEM6.IntermediateDatastructure.Geometry;
using StructureCore = Dlubal.Api.Rfem.StructureCore;

namespace BH.Adapter.RFEM6
{
    public static partial class Convert
    {
        public static Bar FromRFEM(this StructureCore.Member member, Node node0, Node node1, ISectionProperty section, Dictionary<int, Node> nodes, StructureCore.Line line)
        {
            double orientationAngle = member.RotationAngle;
            Node helpNode = null;
            if (member.RotationSpecificationType == StructureCore.Member.Types.RotationSpecificationType.ToNode
                && member.RotationHelpNode > 0
                && nodes != null
                && nodes.TryGetValue(member.RotationHelpNode, out helpNode)
                && helpNode != null)
            {
                // RFEM puts the help node in the member's local x-y plane (rotation plane XY) or x-z plane (XZ).
                // BHoM stores the local z-axis as OrientationAngle.
                bool helpNodeOnLocalY = member.RotationPlaneType != StructureCore.Member.Types.RotationPlaneType.RotationPlaneXz;
                double helpAngle = OrientationFromHelpNode(node0, node1, helpNode, helpNodeOnLocalY);
                if (!double.IsNaN(helpAngle))
                    orientationAngle = helpAngle;
            }
            else
            {
                helpNode = null;
            }

            Bar bar = new Bar
            {
                Start = node0,
                End = node1,
                SectionProperty = section,
                Name = !string.IsNullOrWhiteSpace(member.Comment) ? member.Comment : "member nr." + member.No,
                FEAType = member.Type.FromRFEM(),
                OrientationAngle = orientationAngle,
            };

            List<Node> nodesOnMember = NodesAlongMember(member, nodes);
            if (member.Type == StructureCore.Member.Types.Type.Rigid || helpNode != null || nodesOnMember.Count > 0)
            {
                bar.Fragments.Add(new RFEMMemberData
                {
                    MemberType = member.Type == StructureCore.Member.Types.Type.Rigid ? "Rigid" : "",
                    RotationHelpNode = helpNode,
                    RotationPlane = member.RotationPlaneType == StructureCore.Member.Types.RotationPlaneType.RotationPlaneXz ? MemberRotationPlane.XZ : MemberRotationPlane.XY,
                    NodesOnMember = nodesOnMember,
                });
            }

            if (line != null && line.Type == StructureCore.Line.Types.Type.Polyline && line.DefinitionNodes.Count > 2 && nodes != null)
            {
                RFEMLine memberLine = FromRFEM(line, nodes);
                if (memberLine != null)
                {
                    memberLine.SetRFEM6ID(line.No);
                    bar.Fragments.Add(memberLine);
                }
            }

            bar.SetRFEM6ID(member.No);
            return bar;
        }

        // Nodes RFEM lists in the member's nodes-on-member table. The member's own ends are already the bar ends.
        private static List<Node> NodesAlongMember(StructureCore.Member member, Dictionary<int, Node> nodes)
        {
            List<Node> alongMember = new List<Node>();
            if (member.NodesOnMemberAssignment == null || nodes == null)
                return alongMember;

            foreach (StructureCore.Member.Types.NodesOnMemberAssignmentRow row in member.NodesOnMemberAssignment.Rows.OrderBy(row => row.FromStart))
            {
                if (row.Node <= 0 || row.Node == member.NodeStart || row.Node == member.NodeEnd)
                    continue;
                if (alongMember.Any(existing => existing.GetRFEM6ID() == row.Node))
                    continue;
                if (nodes.TryGetValue(row.Node, out Node node) && node != null)
                    alongMember.Add(node);
            }

            return alongMember;
        }

        // Project the help node onto the section plane and measure it the same way BHoM measures a bar normal.
        // When the help node gives the local y-axis, the normal is x × y, a quarter turn further.
        private static double OrientationFromHelpNode(Node start, Node end, Node help, bool helpNodeOnLocalY)
        {
            if (start?.Position == null || end?.Position == null || help?.Position == null)
                return double.NaN;

            Line centreline = new Line { Start = start.Position, End = end.Position };
            Vector axis = centreline.End - centreline.Start;
            double lengthSquared = axis.SquareLength();
            if (lengthSquared <= BH.oM.Geometry.Tolerance.Distance * BH.oM.Geometry.Tolerance.Distance)
                return double.NaN;

            Vector toHelp = help.Position - centreline.Start;
            Vector normal = toHelp - axis * (toHelp.DotProduct(axis) / lengthSquared);
            if (normal.Length() <= BH.oM.Geometry.Tolerance.Distance)
                return double.NaN;

            if (helpNodeOnLocalY)
                normal = axis.CrossProduct(normal);

            return normal.OrientationAngleLinear(centreline);
        }
    }
}




